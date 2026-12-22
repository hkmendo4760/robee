"""Servo check: center the sensor servo, then optionally sweep it slowly.

Run:  python3 servo_test.py            center and hold (use this to set the horn)
      python3 servo_test.py --sweep    also sweep 60..120 degrees
Stop: Ctrl+C (the servo goes limp)

Never drives the motors: it only switches their channels off.
"""
import argparse
import time

SERVO = 4                    # PCA9685 channel
CENTER, LOW, HIGH = 90, 60, 120
PERIOD_US = 20000            # 50 Hz = one pulse every 20 ms


def to_duty(angle):
    """Angle -> 16-bit duty. 0..180 degrees = 500..2500 us pulse."""
    pulse_us = 500 + angle * 2000 / 180
    return int(pulse_us * 0xFFFF / PERIOD_US)


def sweep(servo):
    """One pass: center -> low -> high -> center, 1 degree per step."""
    path = [*range(CENTER, LOW, -1), *range(LOW, HIGH), *range(HIGH, CENTER - 1, -1)]
    for angle in path:
        servo.duty_cycle = to_duty(angle)
        time.sleep(0.02)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sweep", action="store_true", help="sweep after centering")
    args = ap.parse_args()

    import busio
    from board import SCL, SDA
    from adafruit_pca9685 import PCA9685

    pwm = PCA9685(busio.I2C(SCL, SDA))
    pwm.frequency = 50
    for ch in range(8, 14):                  # motor channels off
        pwm.channels[ch].duty_cycle = 0
    servo = pwm.channels[SERVO]
    try:
        servo.duty_cycle = to_duty(CENTER)
        print(f"channel {SERVO} at {CENTER} degrees. Ctrl+C stops.", flush=True)
        time.sleep(1)
        while True:
            if args.sweep:
                sweep(servo)
            time.sleep(0.5)
    except KeyboardInterrupt:
        print("\ndone")
    finally:
        servo.duty_cycle = 0                 # no pulses = limp
        pwm.deinit()


if __name__ == "__main__":
    main()
