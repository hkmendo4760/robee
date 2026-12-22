#!/usr/bin/env python3
"""Unit tests for the ARM assembly in libpilot.so. Runs without the car.

    make test
"""
import sys

import pilot

lib = pilot.load()
failures = 0


def check(name, got, want):
    global failures
    ok = got == want
    if not ok:
        failures += 1
    print(f"{'PASS' if ok else 'FAIL'}  {name}: got {got}, want {want}")


def fresh():
    st = pilot.PilotState()
    lib.pilot_init(st)
    return st


# ---- echo_to_cm: cm = us * 1124 >> 16 -------------------------------------
for us, cm in [(0, 999), (-1, 999), (50, 2), (1749, 29), (3499, 60),
               (5831, 100), (23324, 400), (23400, 999), (30000, 999)]:
    check(f"echo_to_cm({us})", lib.echo_to_cm(us), cm)

# ---- clamp ----------------------------------------------------------------
check("clamp(5,0,10)", lib.clamp(5, 0, 10), 5)
check("clamp(-3,0,10)", lib.clamp(-3, 0, 10), 0)
check("clamp(15,0,10)", lib.clamp(15, 0, 10), 10)

# ---- ramp (acceleration / deceleration) -----------------------------------
for cur, tgt, step, want in [(0, 50, 5, 5), (48, 50, 5, 50), (0, -50, 5, -5),
                             (10, 10, 5, 10), (-48, -50, 5, -50), (40, 0, 5, 35),
                             (3, -50, 5, -2)]:
    check(f"ramp({cur},{tgt},{step})", lib.ramp(cur, tgt, step), want)

# ---- median3 --------------------------------------------------------------
for a, b, c in [(1, 2, 3), (1, 3, 2), (2, 1, 3), (2, 3, 1), (3, 1, 2), (3, 2, 1)]:
    check(f"median3({a},{b},{c})", lib.median3(a, b, c), 2)
check("median3(999,30,31)", lib.median3(999, 30, 31), 31)

# ---- follow_speed (defaults: target 30, dead 3, kp 3, min 30, fwd 60, rev 45)
st = fresh()
for cm, want in [(30, 0), (33, 0), (27, 0), (34, 30), (45, 45), (50, 60),
                 (80, 60), (149, 60), (150, 0), (999, 0),
                 (25, -30), (20, -30), (10, -45)]:
    check(f"follow_speed(cm={cm})", lib.follow_speed(st, cm), want)

# ---- apply_cmd: modes and the F8 toggle -----------------------------------
st = fresh()
check("start mode", pilot.MODE_NAMES[st.mode], "MANUAL")
lib.apply_cmd(st, ord("A"))
check("A -> targets", (st.tgt_l, st.tgt_r), (45, 45))
lib.apply_cmd(st, ord("L"))
check("L -> targets", (st.tgt_l, st.tgt_r), (-55, 55))
lib.apply_cmd(st, ord("R"))
check("R -> targets", (st.tgt_l, st.tgt_r), (55, -55))
lib.apply_cmd(st, ord("B"))
check("B -> targets", (st.tgt_l, st.tgt_r), (-45, -45))
lib.apply_cmd(st, ord("X"))
check("unknown key ignored", (st.tgt_l, st.tgt_r), (-45, -45))
lib.apply_cmd(st, ord("E"))
check("E -> stop", (st.tgt_l, st.tgt_r), (0, 0))
lib.apply_cmd(st, ord("O"))
check("O toggles ON", pilot.MODE_NAMES[st.mode], "OBSTACLE")
lib.apply_cmd(st, ord("O"))
check("O toggles OFF", pilot.MODE_NAMES[st.mode], "MANUAL")
lib.apply_cmd(st, ord("T"))
check("T -> FOLLOW", pilot.MODE_NAMES[st.mode], "FOLLOW")
lib.apply_cmd(st, ord("T"))
check("T again -> MANUAL", pilot.MODE_NAMES[st.mode], "MANUAL")

# ---- obstacle_step: full maneuver, dt = 50 ms -----------------------------
st = fresh()
lib.obstacle_step(st, 100, 50)
check("clear path cruises", (st.phase, st.tgt_l, st.tgt_r), (0, 45, 45))
lib.obstacle_step(st, 20, 50)
check("obstacle: stop and look", (st.phase, st.tgt_l, st.tgt_r), (8, 0, 0))
lib.obstacle_step(st, 20, 50)
check("keeps waiting while looking", (st.phase, st.tgt_l, st.tgt_r), (8, 0, 0))
st.t_first = 450
lib.choose_side(st, 100, 50)
lib.obstacle_step(st, 100, 0)
check("more room left: phase 1 turns left", (st.phase, st.side, st.tgt_l, st.tgt_r), (1, 1, -55, 55))
ticks = {1: 1}
wheels = {1: (st.tgt_l, st.tgt_r)}
for _ in range(200):
    lib.obstacle_step(st, 100, 50)
    if st.phase == 0:
        break
    ticks[st.phase] = ticks.get(st.phase, 0) + 1
    wheels.setdefault(st.phase, (st.tgt_l, st.tgt_r))
check("phase order", sorted(ticks), [1, 2, 3, 4, 5, 6, 7])
check("phase lengths (loops)", [ticks[p] for p in range(1, 8)], [9, 18, 7, 12, 7, 18, 7])
check("phase wheels", [wheels[p] for p in range(1, 8)],
      [(-55, 55), (45, 45), (55, -55), (45, 45), (55, -55), (45, 45), (-55, 55)])
check("back to cruise", (st.phase, st.tgt_l, st.tgt_r), (0, 45, 45))

# ---- choose_side ----------------------------------------------------------
for left, right, want in [(100, 50, (2, 1, 1)), (50, 100, (2, 1, -1)), (80, 80, (2, 1, 1)),
                          (40, 40, (1, 0, 1)), (10, 41, (2, 1, -1)), (999, 20, (2, 1, 1))]:
    st = fresh()
    st.mode, st.phase = 2, 8
    lib.choose_side(st, left, right)
    check(f"choose_side({left},{right})", (st.mode, st.phase, st.side), want)
    if st.phase == 1:
        check("  first turn time", st.timer_ms, 260)

# going right mirrors every turn
st = fresh()
st.mode, st.phase = 2, 8
lib.choose_side(st, 50, 100)
wheels = {}
for _ in range(200):
    lib.obstacle_step(st, 100, 50)
    if st.phase == 0:
        break
    wheels.setdefault(st.phase, (st.tgt_l, st.tgt_r))
check("going right: phase wheels", [wheels[p] for p in range(1, 8)],
      [(55, -55), (45, 45), (-55, 55), (45, 45), (-55, 55), (45, 45), (55, -55)])

# ---- obstacle_step: too close during the maneuver -------------------------
for phase, near in ((2, 15), (4, 40), (6, 40)):
    st = fresh()
    st.mode, st.phase, st.timer_ms, st.cur_l, st.cur_r = 2, phase, 500, 45, 45
    lib.obstacle_step(st, near - 1, 50)
    check(f"phase {phase} at {near - 1} cm stops and looks",
          (pilot.MODE_NAMES[st.mode], st.phase, st.tgt_l, st.tgt_r, st.cur_l, st.cur_r),
          ("OBSTACLE", 8, 0, 0, 0, 0))
    st.phase, st.timer_ms = phase, 500
    lib.obstacle_step(st, near, 50)
    check(f"phase {phase} at {near} cm keeps going", (st.phase, st.tgt_l), (phase, 45))
st = fresh()
st.mode, st.phase, st.timer_ms = 2, 1, 500
lib.obstacle_step(st, 5, 50)
check("pivot at 5 cm keeps turning", (st.mode, st.phase, st.tgt_l), (2, 1, -55))

# ---- pilot_step: filter + follow + ramp -----------------------------------
st = fresh()
cm = lib.pilot_step(st, ord("T"), 3499, 50)          # 60 cm, history 60,999,999
check("step 1 median still 999", (cm, st.cur_l), (999, 0))
cm = lib.pilot_step(st, 0, 3499, 50)                 # history 60,60,999
check("step 2 follows, ramps", (cm, st.tgt_l, st.cur_l, st.cur_r), (60, 60, 5, 5))
lib.pilot_step(st, 0, 3499, 50)
check("step 3 ramps again", st.cur_l, 10)
lib.pilot_step(st, ord("E"), 3499, 50)
check("E ramps down", (pilot.MODE_NAMES[st.mode], st.tgt_l, st.cur_l), ("MANUAL", 0, 5))

# dt is clamped to 200 ms
st = fresh()
lib.apply_cmd(st, ord("O"))
st.phase, st.timer_ms = 1, 450
lib.pilot_step(st, 0, 5831, 10000)
check("dt clamp 10000 -> 200", st.timer_ms, 250)

print(f"\n{'ALL TESTS PASSED' if failures == 0 else f'{failures} FAILED'}")
sys.exit(1 if failures else 0)
