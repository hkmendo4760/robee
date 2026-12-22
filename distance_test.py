"""Distance check: print what the ultrasonic sensor sees. Never touches the motors.

Run:  python3 distance_test.py      Stop: Ctrl+C
"""
import time
import hw


class Sensor(hw.Car):
    """Only the sensor half of Car: same echo_us(), but no motor board."""

    def __init__(self):
        from gpiozero import OutputDevice, InputDevice
        self.trig, self.echo = OutputDevice(hw.TRIG), InputDevice(hw.ECHO)

    def close(self):
        self.trig.close()
        self.echo.close()


def to_cm(us):
    """Echo time -> cm. Sound travels 343 m/s, out AND back, so divide by 2."""
    return us * 343 / 20000


def main():
    sensor = Sensor()
    print("Move a box closer and farther. Ctrl+C stops.")
    try:
        while True:
            us = sensor.echo_us()
            if us == 0:
                print("  no echo")
            else:
                cm = to_cm(us)
                print(f"{cm:6.1f} cm  " + "#" * min(int(cm / 2), 60), flush=True)
            time.sleep(0.2)
    except KeyboardInterrupt:
        print("\ndone")
    finally:
        sensor.close()


if __name__ == "__main__":
    main()
