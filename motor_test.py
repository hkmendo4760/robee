"""Motor check: each side forward, then both backward. Wheels must be off the ground."""
import time
import hw

car = hw.Car()
try:
    for left, right, name in [(50, 0, "LEFT side forward"),
                              (0, 50, "RIGHT side forward"),
                              (-50, -50, "BOTH sides backward")]:
        print(name)
        car.drive(left, right)
        time.sleep(2)
        car.stop()
        time.sleep(1)
    print("done")
finally:
    car.close()
