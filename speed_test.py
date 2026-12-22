"""Speed sensor check: count the disc slots on each wheel. Never touches the motors.

Run:  python3 speed_test.py      Stop: Ctrl+C
Turn one wheel by hand, exactly one full turn, and read its count.
"""
import time

LEFT_PIN, RIGHT_PIN = 24, 23         # GPIO numbers = Pi pins 18 and 16


class Wheel:
    """Counts pulses from one sensor's D0 pin."""

    def __init__(self, pin):
        from gpiozero import DigitalInputDevice
        self.count = 0
        self.pin = DigitalInputDevice(pin, pull_up=None, active_state=True)
        self.pin.when_activated = self.tick

    def tick(self):
        """gpiozero calls this each time D0 goes from low to high."""
        self.count += 1

    def close(self):
        self.pin.close()


def main():
    left, right = Wheel(LEFT_PIN), Wheel(RIGHT_PIN)
    print("Turn one wheel by hand. Ctrl+C stops.")
    last = None
    try:
        while True:
            now = (left.count, right.count)
            if now != last:                  # print only when something changed
                print(f"left {now[0]:4d}    right {now[1]:4d}", flush=True)
                last = now
            time.sleep(0.1)
    except KeyboardInterrupt:
        print("\ndone")
    finally:
        left.close()
        right.close()


if __name__ == "__main__":
    main()
