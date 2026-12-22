"""Hardware interface for the OSOYOO Raspberry Pi robot car (Model X driver).

This file only sets motor outputs / PWM and times the ultrasonic echo.
It makes NO decisions: every decision is made in libpilot.s.

Wiring on this car (all six motor-driver control pins go to the PCA9685):
    PCA9685 ch 8 -> ENA    ch 9 -> IN1    ch 10 -> IN2
    PCA9685 ch 11 -> IN3   ch 12 -> IN4   ch 13 -> ENB
PCA9685 is at I2C 0x40, 50 Hz, 16-bit duty. A direction "pin" is a channel
held fully on (0xFFFF) or fully off (0).
Ultrasonic sensor (BCM): TRIG = 20, ECHO = 21.
Motor A = IN1/IN2/ENA, motor B = IN3/IN4/ENB. Forward = INx off, INy on.
"""
import math
import time

FULL = 0xFFFF          # 16-bit PCA9685 duty cycle
ENA, IN1, IN2, IN3, IN4, ENB = 8, 9, 10, 11, 12, 13
TRIG, ECHO = 20, 21
FORWARD = -1           # -1: motor plugs run backward since the 2026-12-22 rebuild; 1 = normal
SERVO = 4              # PCA9685 channel that turns the head
SWAPPED = True         # left motor is on driver side B, right on A, since the same rebuild


class Car:
    def __init__(self, swap_sides=False, trim=0):
        from gpiozero import OutputDevice, InputDevice
        import busio
        from board import SCL, SDA
        from adafruit_pca9685 import PCA9685

        self.swap = swap_sides != SWAPPED    # --swap flips whatever SWAPPED says
        self.trim = trim                     # % to slow one wheel: + left, - right
        self.pwm = PCA9685(busio.I2C(SCL, SDA))
        self.pwm.frequency = 50
        self.trig, self.echo = OutputDevice(TRIG), InputDevice(ECHO)
        self.stop()

    def _set(self, channel, duty):
        self.pwm.channels[channel].duty_cycle = duty

    def _motor(self, ina, inb, en, pct):
        """pct: -100..100. Sign = direction, size = PWM duty."""
        if pct > 0:
            self._set(ina, 0); self._set(inb, FULL)      # forward
        elif pct < 0:
            self._set(ina, FULL); self._set(inb, 0)      # reverse
        else:
            self._set(ina, 0); self._set(inb, 0)
        self._set(en, min(abs(pct), 100) * FULL // 100)

    def drive(self, left, right):
        if self.trim > 0:
            left = int(left * (100 - self.trim) / 100)
        elif self.trim < 0:
            right = int(right * (100 + self.trim) / 100)
        if self.swap:                        # after trim, so trim means the real side
            left, right = right, left
        left, right = left * FORWARD, right * FORWARD
        self._motor(IN1, IN2, ENA, left)      # motor A
        self._motor(IN3, IN4, ENB, right)     # motor B

    def echo_us(self, timeout_s=0.03):
        """Fire one ping, return the echo pulse width in microseconds (0 = none)."""
        self.trig.on()
        time.sleep(0.00001)                  # 10 us trigger pulse
        self.trig.off()
        t0 = time.perf_counter()
        while not self.echo.value:           # wait for echo to start
            if time.perf_counter() - t0 > timeout_s:
                return 0
        start = time.perf_counter()
        while self.echo.value:               # time the echo pulse
            if time.perf_counter() - start > timeout_s:
                return 0
        return int((time.perf_counter() - start) * 1_000_000)

    def look(self, angle):
        """Point the head. 90 = straight ahead, 0..180 degrees = 500..2500 us."""
        pulse_us = 500 + angle * 2000 / 180
        self._set(SERVO, int(pulse_us * FULL / 20000))   # 50 Hz = 20000 us

    def stop(self):
        self.drive(0, 0)

    def close(self):
        self.stop()
        self._set(SERVO, 0)                  # no pulses = head goes limp
        self.trig.close()
        self.echo.close()
        self.pwm.deinit()


class FakeCar:
    """Stands in for Car when there's no battery: no pins are touched.

    The fake 'box' drifts between about 15 and 75 cm so follow mode has
    something to react to. With box=False it always returns no echo.
    """

    def __init__(self, box=True):
        self.box = box
        self.t0 = time.monotonic()
        self.left = self.right = 0

    def drive(self, left, right):
        self.left, self.right = left, right

    def look(self, angle):
        pass

    def echo_us(self):
        if not self.box:
            return 0
        t = time.monotonic() - self.t0
        cm = 45 + 30 * math.sin(t / 3)
        return int(cm * 20000 / 343)         # what the sensor would report

    def stop(self):
        self.drive(0, 0)

    def close(self):
        pass
