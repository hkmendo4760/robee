@ ---------------------------------------------------------------------------
@ libpilot.s  -  CSCI 212 Final Project, OSOYOO V4.0 Raspberry Pi robot car
@ Hector Mendoza
@
@ Every decision that uses sensor data is made here, in 32-bit ARM assembly.
@ Python (hw.py / robot.py) only moves pins, times the ultrasonic echo, reads
@ the phone app's UDP packets, and calls pilot_step() once per loop.
@
@ Build:  gcc -g -c libpilot.s -o libpilot.o
@         gcc -shared -o libpilot.so libpilot.o
@
@ Functions (AAPCS: args in r0-r3, result in r0):
@   echo_to_cm(us)                  echo time in microseconds -> cm (999 = none)
@   clamp(x, lo, hi)                limit x to [lo, hi]
@   ramp(cur, target, step)         move cur toward target by at most step
@   median3(a, b, c)                middle value of three (noise filter)
@   follow_speed(st*, cm)           Part 1: speed that holds target_cm
@   apply_cmd(st*, key)             phone-app key -> mode / manual targets
@   obstacle_step(st*, cm, dt_ms)   Part 2: obstacle offset maneuver
@   choose_side(st*, left_cm, right_cm)   which way around
@   pilot_init(st*)                 fill the state struct with defaults
@   pilot_step(st*, key, echo_us, dt_ms)   main decision function, returns cm
@
@ All speeds are signed percents: +forward, -reverse, 0..100.
@ ---------------------------------------------------------------------------

        .arm
        .syntax unified
        .text

@ ---- state struct: 30 x 32-bit ints = 120 bytes (see ICD section 3) ------
        .equ MODE,       0      @ 0 FOLLOW, 1 MANUAL, 2 OBSTACLE
        .equ PHASE,      4      @ obstacle maneuver phase 0..7, 8 = looking
        .equ TIMER,      8      @ ms left in the current phase
        .equ CUR_L,     12      @ OUTPUT: left wheel speed now (after ramp)
        .equ CUR_R,     16      @ OUTPUT: right wheel speed now (after ramp)
        .equ TGT_L,     20      @ wanted left speed (before ramp)
        .equ TGT_R,     24      @ wanted right speed (before ramp)
        .equ CM,        28      @ filtered distance, cm
        .equ H0,        32      @ last three raw distances (median filter)
        .equ H1,        36
        .equ H2,        40
        .equ HIDX,      44      @ next history slot 0..2
        @ tuning values (defaults below, robot.py --set can override)
        .equ TARGET_CM, 48      @ follow distance
        .equ OBS_CM,    52      @ obstacle trigger distance
        .equ CRUISE,    56      @ straight speed (obstacle + manual A/B)
        .equ TURN,      60      @ pivot speed
        .equ STEP,      64      @ max speed change per loop (accel limit)
        .equ T_TURN,    68      @ ms for a ~45 degree pivot
        .equ T_SIDE,    72      @ ms driving out / back diagonally
        .equ T_PASS,    76      @ ms driving alongside the obstacle
        .equ KP,        80      @ follow gain, % per cm of error
        .equ MIN_SPD,   84      @ slowest speed that still moves the car
        .equ MAX_FWD,   88      @ follow mode forward limit
        .equ MAX_REV,   92      @ follow mode reverse limit
        .equ LOST_CM,   96      @ farther than this = no box, stop
        .equ DEAD_CM,  100      @ +/- band around target with no motion
        .equ STOP_CM,  104      @ leaving the first obstacle: closer = look again
        .equ ROOM_CM,  108      @ a side needs more room than this to be chosen
        .equ T_FIRST,  112      @ ms for the first pivot (it starts from a stop)
        .equ SIDE,     116      @ way around: 1 = left, -1 = right
        .equ ST_SIZE,  120

        .equ MODE_FOLLOW,   0
        .equ MODE_MANUAL,   1
        .equ MODE_OBSTACLE, 2

        .equ NO_ECHO,     999
        .equ PHASE_LOOK,    8
        .equ K_STRAIGHT,    0
        .equ K_LEFT,        1
        .equ K_RIGHT,       2
        .equ MAX_DT,      200   @ ignore stalls longer than this (ms)

@ ---------------------------------------------------------------------------
@ int echo_to_cm(int us)
@ Sound goes out and back: cm = us * 343 m/s / 2 = us * 343 / 20000.
@ No divide: 343/20000 * 65536 = 1123.9, so cm = (us * 1124) >> 16.
@ 0 or negative (timeout) or more than 400 cm -> NO_ECHO. Under 2 cm -> 2.
@ ---------------------------------------------------------------------------
        .global echo_to_cm
        .type   echo_to_cm, %function
echo_to_cm:
        push    {fp, lr}
        add     fp, sp, #4

        cmp     r0, #0
        ble     etc_none                @ timeout from hw.py
        ldr     r1, =1124
        mul     r2, r0, r1              @ us * 1124
        lsr     r0, r2, #16             @ / 65536
        cmp     r0, #2
        movlt   r0, #2                  @ sensor minimum
        cmp     r0, #400
        bgt     etc_none                @ beyond sensor range
        b       etc_done
etc_none:
        ldr     r0, =NO_ECHO
etc_done:
        sub     sp, fp, #4
        pop     {fp, pc}

@ ---------------------------------------------------------------------------
@ int clamp(int x, int lo, int hi)
@ ---------------------------------------------------------------------------
        .global clamp
        .type   clamp, %function
clamp:
        push    {fp, lr}
        add     fp, sp, #4

        cmp     r0, r1
        movlt   r0, r1                  @ x < lo  -> lo
        cmp     r0, r2
        movgt   r0, r2                  @ x > hi  -> hi

        sub     sp, fp, #4
        pop     {fp, pc}

@ ---------------------------------------------------------------------------
@ int ramp(int cur, int target, int step)
@ Acceleration / deceleration control: speed changes by at most `step`
@ per loop, so the car speeds up and slows down smoothly, and a change of
@ direction passes through 0 instead of jerking.
@ ---------------------------------------------------------------------------
        .global ramp
        .type   ramp, %function
ramp:
        push    {fp, lr}
        add     fp, sp, #4

        cmp     r1, r0
        beq     ramp_done               @ already there
        bgt     ramp_up
        sub     r0, r0, r2              @ slow down / reverse harder
        cmp     r0, r1
        movlt   r0, r1                  @ don't overshoot
        b       ramp_done
ramp_up:
        add     r0, r0, r2              @ speed up
        cmp     r0, r1
        movgt   r0, r1                  @ don't overshoot
ramp_done:
        sub     sp, fp, #4
        pop     {fp, pc}

@ ---------------------------------------------------------------------------
@ int median3(int a, int b, int c)
@ median = max( min(a,b), min( max(a,b), c ) )
@ Throws away one bad ultrasonic reading out of any three.
@ ---------------------------------------------------------------------------
        .global median3
        .type   median3, %function
median3:
        push    {fp, lr}
        add     fp, sp, #4

        cmp     r0, r1                  @ put min(a,b) in r0, max(a,b) in r1
        movgt   r3, r0
        movgt   r0, r1
        movgt   r1, r3
        cmp     r1, r2
        movgt   r1, r2                  @ r1 = min(max(a,b), c)
        cmp     r0, r1
        movlt   r0, r1                  @ r0 = max(min(a,b), r1)

        sub     sp, fp, #4
        pop     {fp, pc}

@ ---------------------------------------------------------------------------
@ int follow_speed(state *st, int cm)          (Part 1)
@ Proportional control: err = cm - target.
@   cm >= lost_cm (or no echo)  -> 0     (box gone: stop)
@   |err| <= dead_cm            -> 0     (close enough: hold)
@   otherwise speed = err * kp, limited to [-max_rev, max_fwd],
@   and pushed up to +/-min_spd so the motors don't stall.
@ Too far -> drive forward, too close -> back up.
@ ---------------------------------------------------------------------------
        .global follow_speed
        .type   follow_speed, %function
follow_speed:
        push    {r4, r5, fp, lr}
        add     fp, sp, #12
        mov     r4, r0                  @ r4 = st

        ldr     r2, [r4, #LOST_CM]
        cmp     r1, r2
        bge     fs_zero                 @ nothing to follow

        ldr     r2, [r4, #TARGET_CM]
        sub     r5, r1, r2              @ r5 = err

        ldr     r2, [r4, #DEAD_CM]
        cmp     r5, r2
        bgt     fs_calc                 @ err > dead
        rsb     r3, r2, #0
        cmp     r5, r3
        bge     fs_zero                 @ -dead <= err <= dead
fs_calc:
        ldr     r2, [r4, #KP]
        mul     r0, r5, r2              @ speed = err * kp
        ldr     r1, [r4, #MAX_REV]
        rsb     r1, r1, #0              @ lo = -max_rev
        ldr     r2, [r4, #MAX_FWD]      @ hi =  max_fwd
        bl      clamp

        cmp     r0, #0
        beq     fs_done
        ldr     r2, [r4, #MIN_SPD]
        bgt     fs_pos
        rsb     r3, r2, #0              @ reverse: at least -min_spd
        cmp     r0, r3
        movgt   r0, r3
        b       fs_done
fs_pos:
        cmp     r0, r2                  @ forward: at least min_spd
        movlt   r0, r2
        b       fs_done
fs_zero:
        mov     r0, #0
fs_done:
        sub     sp, fp, #12
        pop     {r4, r5, fp, pc}

@ ---------------------------------------------------------------------------
@ void apply_cmd(state *st, int key)            (phone app, UDP port 8888)
@   'O' (F8 Obstacle)  toggle  MANUAL/FOLLOW -> OBSTACLE,  OBSTACLE -> MANUAL
@   'T' (F7)           toggle  -> FOLLOW,  FOLLOW -> MANUAL
@   'A' fwd  'B' back  'L' pivot left  'R' pivot right  'E' stop
@       (drive keys always switch to MANUAL, so the app can take over)
@ Leaving OBSTACLE or FOLLOW sets the targets to 0, so the car ramps to a stop.
@ ---------------------------------------------------------------------------
        .global apply_cmd
        .type   apply_cmd, %function
apply_cmd:
        push    {r4, r5, fp, lr}
        add     fp, sp, #12
        mov     r4, r0                  @ r4 = st
        ldr     r5, [r4, #MODE]         @ r5 = current mode

        cmp     r1, #'O'
        beq     ac_key_o
        cmp     r1, #'T'
        beq     ac_key_t
        cmp     r1, #'A'
        beq     ac_fwd
        cmp     r1, #'B'
        beq     ac_back
        cmp     r1, #'L'
        beq     ac_left
        cmp     r1, #'R'
        beq     ac_right
        cmp     r1, #'E'
        beq     ac_stop
        b       ac_done                 @ unknown key: ignore

ac_key_o:
        cmp     r5, #MODE_OBSTACLE
        beq     ac_stop                 @ obstacle ON -> OFF (manual, stop)
        mov     r2, #MODE_OBSTACLE      @ obstacle OFF -> ON
        str     r2, [r4, #MODE]
        mov     r2, #0
        str     r2, [r4, #PHASE]        @ start cruising straight
        str     r2, [r4, #TIMER]
        b       ac_done

ac_key_t:
        cmp     r5, #MODE_FOLLOW
        beq     ac_stop                 @ follow ON -> OFF
        mov     r2, #MODE_FOLLOW
        str     r2, [r4, #MODE]
        b       ac_done

ac_fwd:
        ldr     r2, [r4, #CRUISE]       @ left = right = +cruise
        mov     r3, r2
        b       ac_manual
ac_back:
        ldr     r2, [r4, #CRUISE]       @ left = right = -cruise
        rsb     r2, r2, #0
        mov     r3, r2
        b       ac_manual
ac_left:
        ldr     r3, [r4, #TURN]         @ right wheel forward
        rsb     r2, r3, #0              @ left wheel back
        b       ac_manual
ac_right:
        ldr     r2, [r4, #TURN]         @ left wheel forward
        rsb     r3, r2, #0              @ right wheel back
        b       ac_manual
ac_stop:
        mov     r2, #0
        mov     r3, #0
ac_manual:
        mov     r1, #MODE_MANUAL
        str     r1, [r4, #MODE]
        str     r2, [r4, #TGT_L]
        str     r3, [r4, #TGT_R]
ac_done:
        sub     sp, fp, #12
        pop     {r4, r5, fp, pc}

@ ---------------------------------------------------------------------------
@ void obstacle_step(state *st, int cm, int dt_ms)      (Part 2)
@ Phase 0 = cruise straight at `cruise`. When cm < obs_cm, run a timed
@ offset maneuver that ends on the ORIGINAL line and heading:
@
@   1 pivot left  ~45  (t_turn)        5 pivot right ~45  (t_turn)
@   2 forward          (t_side)        6 forward          (t_side)
@   3 pivot right ~45  (t_turn)        7 pivot left  ~45  (t_turn)
@   4 forward, beside the obstacle (t_pass)     then back to phase 0
@
@ Phases 1-3 move the car sideways off the line, 4 passes the obstacle,
@ 5-7 mirror 1-3 back onto the line. No encoders, so turns are timed.
@ That is the way around on the LEFT. SIDE = -1 swaps every left and right.
@ Phase 8 comes first: stand still while robot.py turns the head and
@ measures both sides. choose_side then starts phase 1.
@ Something close while driving forward -> back to phase 8, look again:
@   phase 2 (still beside the obstacle)  cm < stop_cm
@   phases 4 and 6 (should be clear)     cm < obs_cm
@ ---------------------------------------------------------------------------
        .global obstacle_step
        .type   obstacle_step, %function
obstacle_step:
        push    {r4, r5, r6, r7, fp, lr}
        add     fp, sp, #20
        mov     r4, r0                  @ r4 = st
        ldr     r5, [r4, #PHASE]        @ r5 = phase

        cmp     r5, #0
        bne     os_maneuver
        ldr     r3, [r4, #OBS_CM]       @ cruising: anything ahead?
        cmp     r1, r3
        bge     os_straight             @ path clear
        b       os_look                 @ obstacle!

os_maneuver:
        cmp     r5, #PHASE_LOOK
        beq     os_halt                 @ still looking: stay put
        tst     r5, #1
        bne     os_timer                @ odd phase = pivoting, no check
        cmp     r5, #2
        ldreq   r3, [r4, #STOP_CM]
        ldrne   r3, [r4, #OBS_CM]
        cmp     r1, r3
        blt     os_look                 @ something new in the way
os_timer:
        ldr     r3, [r4, #TIMER]
        sub     r3, r3, r2              @ timer -= dt
        str     r3, [r4, #TIMER]
        cmp     r3, #0
        bgt     os_apply                @ phase not finished yet

        adr     r6, obs_next_dur        @ phase done: look up next duration
        ldr     r7, [r6, r5, lsl #2]    @ r7 = struct offset of that time
        add     r5, r5, #1
        cmp     r5, #8
        moveq   r5, #0                  @ after phase 7 -> cruise again
        str     r5, [r4, #PHASE]
        cmp     r5, #0
        beq     os_straight
        ldr     r3, [r4, r7]
        str     r3, [r4, #TIMER]

os_apply:
        adr     r6, obs_kind            @ what do the wheels do in this phase?
        ldr     r7, [r6, r5, lsl #2]
        cmp     r7, #K_STRAIGHT
        beq     os_straight
        ldr     r3, [r4, #SIDE]
        cmp     r3, #0
        rsblt   r7, r7, #3              @ going right: K_LEFT <-> K_RIGHT
        cmp     r7, #K_LEFT
        beq     os_left
        cmp     r7, #K_RIGHT
        beq     os_right
os_straight:
        ldr     r3, [r4, #CRUISE]       @ both wheels forward, constant speed
        str     r3, [r4, #TGT_L]
        str     r3, [r4, #TGT_R]
        b       os_done
os_look:
        mov     r3, #PHASE_LOOK         @ stop and look both ways
        str     r3, [r4, #PHASE]
os_halt:
        mov     r3, #0
        str     r3, [r4, #TGT_L]
        str     r3, [r4, #TGT_R]
        str     r3, [r4, #CUR_L]        @ skip the ramp: stop right now
        str     r3, [r4, #CUR_R]
        b       os_done
os_left:
        ldr     r3, [r4, #TURN]         @ pivot left: right fwd, left back
        str     r3, [r4, #TGT_R]
        rsb     r3, r3, #0
        str     r3, [r4, #TGT_L]
        b       os_done
os_right:
        ldr     r3, [r4, #TURN]         @ pivot right: left fwd, right back
        str     r3, [r4, #TGT_L]
        rsb     r3, r3, #0
        str     r3, [r4, #TGT_R]
os_done:
        sub     sp, fp, #20
        pop     {r4, r5, r6, r7, fp, pc}

@ wheel action for phases 0..7
obs_kind:
        .word   K_STRAIGHT, K_LEFT, K_STRAIGHT, K_RIGHT
        .word   K_STRAIGHT, K_RIGHT, K_STRAIGHT, K_LEFT
@ when phase i ends, the next phase lasts [st + obs_next_dur[i]] ms
obs_next_dur:
        .word   0, T_SIDE, T_TURN, T_PASS, T_TURN, T_SIDE, T_TURN, 0

@ ---------------------------------------------------------------------------
@ void pilot_init(state *st)    copy the defaults table into the struct
@ ---------------------------------------------------------------------------
@ void choose_side(state *st, int left_cm, int right_cm)
@ Called once after looking both ways (phase 8).
@   roomier side <= room_cm  -> blocked: stay stopped, MANUAL
@   otherwise                -> go around on the roomier side (tie = left)
@ ---------------------------------------------------------------------------
        .global choose_side
        .type   choose_side, %function
choose_side:
        push    {fp, lr}
        add     fp, sp, #4

        cmp     r1, r2
        movge   r3, #1                  @ left has more room (or equal)
        mvnlt   r3, #0                  @ right has more room: -1
        movlt   r1, r2                  @ r1 = the bigger distance
        str     r3, [r0, #SIDE]

        ldr     r3, [r0, #ROOM_CM]
        cmp     r1, r3
        ble     cs_blocked
        mov     r3, #1                  @ start the maneuver
        str     r3, [r0, #PHASE]
        ldr     r3, [r0, #T_FIRST]
        str     r3, [r0, #TIMER]
        b       cs_done
cs_blocked:
        mov     r3, #MODE_MANUAL
        str     r3, [r0, #MODE]
        mov     r3, #0
        str     r3, [r0, #PHASE]
cs_done:
        sub     sp, fp, #4
        pop     {fp, pc}

@ ---------------------------------------------------------------------------
        .global pilot_init
        .type   pilot_init, %function
pilot_init:
        push    {fp, lr}
        add     fp, sp, #4

        adr     r1, defaults
        mov     r2, #0                  @ byte offset
pi_loop:
        ldr     r3, [r1, r2]
        str     r3, [r0, r2]
        add     r2, r2, #4
        cmp     r2, #ST_SIZE
        blt     pi_loop

        sub     sp, fp, #4
        pop     {fp, pc}

defaults:
        .word   MODE_MANUAL, 0, 0               @ mode, phase, timer
        .word   0, 0, 0, 0                      @ cur_l, cur_r, tgt_l, tgt_r
        .word   NO_ECHO, NO_ECHO, NO_ECHO, NO_ECHO, 0   @ cm, h0-h2, hidx
        .word   30                              @ target_cm
        .word   40                              @ obs_cm
        .word   45                              @ cruise %
        .word   55                              @ turn %
        .word   5                               @ step % per loop
        .word   320                             @ t_turn ms
        .word   900                             @ t_side ms
        .word   600                             @ t_pass ms
        .word   3                               @ kp
        .word   30                              @ min_spd %
        .word   60                              @ max_fwd %
        .word   45                              @ max_rev %
        .word   150                             @ lost_cm
        .word   3                               @ dead_cm
        .word   15                              @ stop_cm
        .word   40                              @ room_cm
        .word   200                             @ t_first ms
        .word   1                               @ side

@ ---------------------------------------------------------------------------
@ int pilot_step(state *st, int key, int echo_us, int dt_ms)
@ Called once per loop by robot.py. Returns the filtered distance in cm.
@   1. echo time -> cm, store in a 3-slot history, take the median
@   2. apply the app key (0 = no key this loop)
@   3. mode decides the target wheel speeds
@   4. ramp the real wheel speeds toward the targets (accel/decel)
@ Outputs for hw.py: st->cur_l, st->cur_r.
@ ---------------------------------------------------------------------------
        .global pilot_step
        .type   pilot_step, %function
pilot_step:
        push    {r4, r5, r6, r7, fp, lr}
        add     fp, sp, #20
        mov     r4, r0                  @ r4 = st
        mov     r5, r1                  @ r5 = key
        mov     r6, r3                  @ r6 = dt_ms

        @ 1. sensor -> filtered cm
        mov     r0, r2
        bl      echo_to_cm
        ldr     r1, [r4, #HIDX]
        add     r2, r4, #H0
        str     r0, [r2, r1, lsl #2]    @ history[hidx] = cm
        add     r1, r1, #1
        cmp     r1, #3
        moveq   r1, #0
        str     r1, [r4, #HIDX]
        ldr     r0, [r4, #H0]
        ldr     r1, [r4, #H1]
        ldr     r2, [r4, #H2]
        bl      median3
        str     r0, [r4, #CM]
        mov     r7, r0                  @ r7 = cm

        mov     r0, r6                  @ dt = clamp(dt, 0, MAX_DT)
        mov     r1, #0
        mov     r2, #MAX_DT
        bl      clamp
        mov     r6, r0

        @ 2. phone app key
        cmp     r5, #0
        beq     ps_mode
        mov     r0, r4
        mov     r1, r5
        bl      apply_cmd

        @ 3. mode -> targets
ps_mode:
        ldr     r0, [r4, #MODE]
        cmp     r0, #MODE_FOLLOW
        beq     ps_follow
        cmp     r0, #MODE_OBSTACLE
        beq     ps_obstacle
        b       ps_ramp                 @ MANUAL: targets came from keys
ps_follow:
        mov     r0, r4
        mov     r1, r7
        bl      follow_speed
        str     r0, [r4, #TGT_L]
        str     r0, [r4, #TGT_R]
        b       ps_ramp
ps_obstacle:
        mov     r0, r4
        mov     r1, r7
        mov     r2, r6
        bl      obstacle_step

        @ 4. acceleration / deceleration
ps_ramp:
        ldr     r0, [r4, #CUR_L]
        ldr     r1, [r4, #TGT_L]
        ldr     r2, [r4, #STEP]
        bl      ramp
        str     r0, [r4, #CUR_L]
        ldr     r0, [r4, #CUR_R]
        ldr     r1, [r4, #TGT_R]
        ldr     r2, [r4, #STEP]
        bl      ramp
        str     r0, [r4, #CUR_R]

        mov     r0, r7                  @ return cm
        sub     sp, fp, #20
        pop     {r4, r5, r6, r7, fp, pc}

        .ltorg
        .section .note.GNU-stack,"",%progbits
