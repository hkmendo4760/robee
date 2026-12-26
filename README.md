# Robee

A homemade robot car. It drives from a phone app or by voice, follows you,
and steers around things in its way.

A Raspberry Pi 3 B+ runs it. ARM assembly makes the driving decisions, and Python handles the hardware.

| Robee can | How |
|---|---|
| Drive from a phone | OSOYOO app over Wi-Fi |
| Drive by voice | Say "hey robee, go forward". Works offline |
| Follow you | Keeps about 30 cm away |
| Avoid obstacles | Stops, looks both ways, takes the roomier side |
| Show a face | Small OLED screen that reacts to what you say |

## Wiring

![Robee block diagram](block_diagram.svg)

Pin by pin: [wiring_diagram.svg](wiring_diagram.svg)

## Files

| File | Language | Role |
|---|---|---|
| `libpilot.s` | **ARM assembly** | Every decision that uses sensor data: echo → cm, median filter, follow speed, obstacle maneuver, mode toggles, acceleration ramp |
| `hw.py` | Python | Robot hardware interface only (pins, PWM, echo timing). Adapted from OSOYOO `picar-udp-control4.py` |
| `robot.py` | Python | Loop: read UDP key, time echo, call `pilot_step()`, apply wheel speeds, log CSV |
| `pilot.py` | Python | ctypes binding: struct layout and function signatures |
| `test_pilot.py` | Python | Unit tests for every assembly function |
| `voice_test.py` | Python | Listens to a USB mic and prints the command heard (offline, uses Vosk; motors never run) |
| `voice_drive.py` | Python | Drives by voice: starts `robot.py` and sends it app letters; every move stops by itself |
| `face.py` | Python | Robee's face: reacts to what the voice programs heard |
| `oled_test.py` | Python | Draws a blinking face on the SSD1306 screen (I2C 0x3C; nothing moves) |
| `send_key.py` | Python | Send an app key without the phone |
| `Makefile` | make | Build `libpilot.so`, run tests, run the car |

Needs **32-bit** Raspberry Pi OS, I2C enabled, and the pip packages
`adafruit-circuitpython-pca9685 adafruit-circuitpython-servokit` (installed with `--break-system-packages`).

## Build and test (no batteries needed)

```
make            # builds libpilot.so
make test       # runs the assembly unit tests
make dry        # fake sensor, no motors: watch the decisions print
```

While `make dry` runs, send keys from a second shell, `python3 send_key.py O`, or from the phone app.

## Run on the car

```
make run        # starts in MANUAL, drive with the app
make follow     # starts in FOLLOW
```

App keys: **F8 (O)** toggles obstacle mode on and off, **F7 (T)** toggles follow mode,
arrows (A/B/L/R) drive, and stop (E) stops. In the app, set the car's IP address and port 8888.

The motor plugs are swapped on this car (`SWAPPED` in `hw.py`). If left and right are ever reversed, add `--swap`: `python3 robot.py --swap`.

## Tuning without rebuilding

```
python3 robot.py --mode obstacle --set t_turn=500 --set t_side=650
```

| Field | Default | Meaning |
|---|---|---|
| target_cm | 30 | follow distance |
| obs_cm | 40 | obstacle trigger distance |
| cruise | 45 | straight speed % |
| turn | 55 | pivot speed % |
| step | 5 | max % change per loop (accel limit) |
| t_turn | 320 | ms for a ~45° pivot |
| t_side | 900 | ms on each diagonal |
| t_pass | 600 | ms driving beside the obstacle |
| kp, min_spd, max_fwd, max_rev | 3, 30, 60, 45 | follow controller |
| lost_cm, dead_cm | 150, 3 | stop when farther than this; no motion within ±dead |
| room_cm | 40 | after looking both ways, a side needs more room than this |
| t_first | 260 | ms for the first turn, which starts from a stop |
| stop_cm | 15 | just after the first turn: closer than this = stop and look again |

Each run writes `logs/run_<date>_<time>.csv` (distance, mode, phase, targets, wheel speeds).
