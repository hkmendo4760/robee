"""Look both ways: turn the head, measure each side, say which has more room.

Run:  python3 look_test.py      Stop: Ctrl+C
The wheels never turn.
"""
import time

import hw
from distance_test import to_cm

LEFT, CENTER, RIGHT = 150, 90, 30    # head angles: 60 degrees each way, to see past a wide object
SETTLE = 0.6                         # seconds for the head to stop moving
PINGS = 5                            # readings per side; we keep the middle one
FAR = 400                            # no echo = nothing in range
ROOM = 40                            # a side needs more than this many cm


def measure(car):
    """Take several readings and return the middle one, so one bad ping can't fool us."""
    readings = []
    for _ in range(PINGS):
        us = car.echo_us()
        readings.append(to_cm(us) if us else FAR)
        time.sleep(0.06)                     # let the last echo die out
    return sorted(readings)[PINGS // 2]


def look(car, angle):
    """Turn the head, wait for it to settle, then measure."""
    car.look(angle)
    time.sleep(SETTLE)
    return measure(car)


def pick_side(left, right):
    """The side with more room, or BLOCKED if neither has enough."""
    if max(left, right) <= ROOM:
        return "BLOCKED"
    return "LEFT" if left >= right else "RIGHT"


def main():
    car = hw.Car()
    try:
        print("Looking both ways. Ctrl+C stops.", flush=True)
        while True:
            left = look(car, LEFT)
            right = look(car, RIGHT)
            ahead = look(car, CENTER)
            print(f"left {left:4.0f}   ahead {ahead:4.0f}   right {right:4.0f}   "
                  f"-> {pick_side(left, right)}", flush=True)
            time.sleep(1)
    except KeyboardInterrupt:
        print("\ndone")
    finally:
        car.close()


if __name__ == "__main__":
    main()
