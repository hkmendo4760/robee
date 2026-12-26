"""Screen test: draw Robee's face and blink.

Run:  python3 oled_test.py      Stop: Ctrl+C (the screen goes dark)
The wheels and the head never move: this only talks to the screen.
"""
import time

ADDRESS = 0x3C                       # the screen's address on the I2C bus
WIDTH, HEIGHT = 128, 64              # pixels
COMMAND, PIXELS = 0x00, 0x40         # first byte: what kind of data follows

# wake-up commands for the SSD1306 chip (values from its datasheet)
SETUP = [0xAE,                       # screen off while we set it up
         0xD5, 0x80, 0xA8, 0x3F,     # clock speed, 64 rows
         0xD3, 0x00, 0x40,           # no vertical shift, start at row 0
         0x8D, 0x14,                 # make the higher voltage the pixels need
         0x20, 0x00,                 # fill left to right, then the next page
         0xA1, 0xC8, 0xDA, 0x12,     # right way up
         0x81, 0x8F,                 # medium brightness
         0xD9, 0xF1, 0xDB, 0x40,     # pixel timing
         0xA4, 0xA6, 0xAF]           # show our pixels, not inverted, screen on


class Screen:
    """Draw into memory first, then show() sends the whole picture."""

    def __init__(self, i2c):
        self.i2c = i2c
        self.memory = bytearray(WIDTH * HEIGHT // 8)     # 1 bit per pixel = 1024 bytes
        self.send(COMMAND, SETUP)

    def send(self, kind, data):
        while not self.i2c.try_lock():
            time.sleep(0.001)
        try:
            self.i2c.writeto(ADDRESS, bytes([kind, *data]))
        finally:
            self.i2c.unlock()

    def clear(self):
        self.memory = bytearray(len(self.memory))

    def dot(self, x, y):
        """Each byte is 8 pixels stacked up, so: which byte, then which bit."""
        self.memory[x + (y // 8) * WIDTH] |= 1 << (y % 8)

    def show(self):
        self.send(COMMAND, [0x21, 0, WIDTH - 1, 0x22, 0, HEIGHT // 8 - 1])   # start at top left
        for i in range(0, len(self.memory), 32):
            self.send(PIXELS, self.memory[i:i + 32])

    def off(self):
        self.send(COMMAND, [0xAE])


def draw_eye(screen, cx, cy, is_open):
    """A filled circle, or a flat line when closed."""
    r = 10
    for y in range(-r, r + 1):
        for x in range(-r, r + 1):
            if x * x + y * y <= r * r and (is_open or abs(y) <= 1):
                screen.dot(cx + x, cy + y)


def draw_smile(screen):
    """A curve that is lowest in the middle, 3 pixels thick."""
    for x in range(-22, 23):
        y = 56 - 12 * x * x // (22 * 22)
        for thick in range(3):
            screen.dot(64 + x, y + thick)


def face(screen, eyes_open=True):
    screen.clear()
    draw_eye(screen, 38, 22, eyes_open)
    draw_eye(screen, 90, 22, eyes_open)
    draw_smile(screen)
    screen.show()


def main():
    import busio
    from board import SCL, SDA

    screen = Screen(busio.I2C(SCL, SDA))
    print("Robee has a face. Ctrl+C stops.", flush=True)
    try:
        while True:
            face(screen)
            time.sleep(3)
            face(screen, eyes_open=False)            # blink
            time.sleep(0.1)
    except KeyboardInterrupt:
        print("\ndone")
    finally:
        screen.off()


if __name__ == "__main__":
    main()
