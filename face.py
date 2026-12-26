"""Robee's face: shows what the voice programs heard. The wheels never move.

voice_test.py and voice_drive.py start this file by themselves.
Try the faces alone:  python3 face.py demo      Stop: Ctrl+C
"""
import os
import select
import subprocess
import sys
import time

from oled_test import Screen, draw_eye, draw_smile

# mood -> seconds before Robee goes back to its resting face (None = stays)
MOODS = {
    "REST": None,
    "LISTEN": 3,                     # same as WAIT in voice_test.py
    "FORWARD": 1.5,
    "BACK": 1.5,
    "LEFT": 1,
    "RIGHT": 1,
    "FOLLOW": None,                  # hearts until another command
    "STOP": 1.5,
}
EYES = (38, 90)                      # x of each eye; y is 22
LOOK = {"LEFT": 14, "RIGHT": -14}    # Robee's left is on YOUR right when you face it


def draw_ring(screen, cx, cy, outer, inner):
    for y in range(-outer, outer + 1):
        for x in range(-outer, outer + 1):
            if inner * inner <= x * x + y * y <= outer * outer:
                screen.dot(cx + x, cy + y)


def draw_happy_eye(screen, cx, cy):
    """An upside-down smile: ^"""
    for x in range(-11, 12):
        for thick in range(4):
            screen.dot(cx + x, cy - 6 + x * x // 10 + thick)


def draw_heart(screen, cx, cy):
    """Two circles on top, narrowing to a point."""
    for y in range(-9, 13):
        for x in range(-12, 13):
            bumps = (abs(x) - 6) ** 2 + (y + 3) ** 2 <= 36
            point = y >= -1 and abs(x) <= 11 - y
            if bumps or point:
                screen.dot(cx + x, cy + y)


def draw_line(screen):
    for x in range(-16, 17):
        for thick in range(3):
            screen.dot(64 + x, 50 + thick)


def draw(screen, mood, eyes_open=True):
    screen.clear()
    for x in EYES:
        if not eyes_open:
            draw_eye(screen, x, 22, False)
        elif mood == "LISTEN":
            draw_ring(screen, x, 20, 15, 11)         # wide open
            draw_ring(screen, x, 20, 5, 0)
        elif mood in ("FORWARD", "BACK"):
            draw_happy_eye(screen, x, 22)
        elif mood == "FOLLOW":
            draw_heart(screen, x, 20)
        else:
            draw_eye(screen, x + LOOK.get(mood, 0), 22, True)
    if mood == "LISTEN":
        draw_ring(screen, 64, 52, 7, 4)              # a small "o"
    elif mood == "STOP":
        draw_line(screen)
    else:
        draw_smile(screen)
    screen.show()


def run(screen):
    """Show each mood that arrives, one word per line, until the sender closes."""
    resting = mood = "REST"
    draw(screen, mood)
    ends = None                                      # when this mood is over
    while True:
        wait = 3 if ends is None else max(0, ends - time.monotonic())
        if select.select([0], [], [], wait)[0]:      # wake up early if a word arrives
            words = os.read(0, 1024).decode().split()
            if not words:
                return                               # the voice program ended
            for word in words:
                new = resting if word == "REST" else word
                if word in ("FOLLOW", "STOP", "FORWARD", "BACK", "LEFT", "RIGHT"):
                    resting = "FOLLOW" if word == "FOLLOW" else "REST"
            seconds = MOODS[new]
            ends = seconds and time.monotonic() + seconds
        elif ends is None:                           # nothing said: blink
            draw(screen, mood, eyes_open=False)
            time.sleep(0.1)
            draw(screen, mood)
            continue
        else:
            new, ends = resting, None
        if new != mood:
            mood = new
            draw(screen, mood)


class Face:
    """What the voice programs use. No screen? They keep working without a face."""

    def __init__(self):
        # its own program, so a slow screen can never delay "stop"
        self.program = subprocess.Popen(["/usr/bin/python3", os.path.abspath(__file__)],
                                        stdin=subprocess.PIPE, start_new_session=True)

    def show(self, mood):
        try:
            self.program.stdin.write(mood.encode() + b"\n")
            self.program.stdin.flush()
        except OSError:
            pass                                     # the face program quit

    def close(self):
        try:
            self.program.stdin.close()               # face.py sees this and turns the screen off
        except OSError:
            pass
        try:
            self.program.wait(timeout=2)
        except subprocess.TimeoutExpired:
            self.program.kill()


def demo(screen):
    while True:
        for mood in MOODS:
            print(mood, flush=True)
            draw(screen, mood)
            time.sleep(2)


def main():
    try:
        import busio
        from board import SCL, SDA
        screen = Screen(busio.I2C(SCL, SDA))
    except Exception as problem:                     # not plugged in, or library missing
        raise SystemExit(f"No face today, the screen did not answer: {problem}")
    try:
        demo(screen) if sys.argv[1:] == ["demo"] else run(screen)
    except KeyboardInterrupt:
        print("\ndone")
    except OSError as problem:
        raise SystemExit(f"The face stopped: {problem}")
    finally:
        try:
            screen.off()
        except OSError:
            pass


if __name__ == "__main__":
    main()
