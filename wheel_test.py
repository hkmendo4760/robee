"""Wheel comparison: run both wheels at the same power and count which is slower.

Wheels must be OFF THE GROUND.
Run:  python3 wheel_test.py      Stop: Ctrl+C
"""
import time

import hw
from speed_test import LEFT_PIN, RIGHT_PIN, Wheel

POWERS = (30, 45, 60)      # percent, same for both wheels
SPIN_UP = 1.0              # seconds to reach a steady speed before counting
COUNT_FOR = 3.0            # seconds of counting
MIN_GAP = 0.003            # pulses closer than 3 ms are noise: ignore them
SAME = 10                  # a difference under 10 % counts as even


class CleanWheel(Wheel):
    """A Wheel that ignores false pulses."""

    def __init__(self, pin):
        self.last = 0.0
        super().__init__(pin)

    def tick(self):
        now = time.monotonic()
        if now - self.last >= MIN_GAP:
            self.count += 1
        self.last = now


def compare(left, right):
    """Turn two counts into a sentence."""
    if left == 0 and right == 0:
        return "no counts on either side"
    if left == 0 or right == 0:
        side = "LEFT" if left == 0 else "RIGHT"
        return f"{side} is 0: did that wheel turn?"
    slower = "LEFT" if left < right else "RIGHT"
    pct = round(100 * abs(left - right) / max(left, right))
    return "about even" if pct < SAME else f"{slower} slower by {pct}%"


def main():
    car = hw.Car()
    wheels = []
    try:
        wheels = [CleanWheel(LEFT_PIN), CleanWheel(RIGHT_PIN)]
        left, right = wheels
        print("Wheels off the ground! Starting in 3 seconds. Ctrl+C stops.", flush=True)
        time.sleep(3)
        for power in POWERS:
            car.drive(power, power)
            time.sleep(SPIN_UP)
            l0, r0 = left.count, right.count
            time.sleep(COUNT_FOR)
            l, r = left.count - l0, right.count - r0
            car.stop()
            print(f"power {power}%   left {l:4d}   right {r:4d}   {compare(l, r)}", flush=True)
            time.sleep(1)
        print("done")
    except KeyboardInterrupt:
        print("\nstopped")
    finally:
        car.close()
        for w in wheels:
            w.close()


if __name__ == "__main__":
    main()
