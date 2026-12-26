"""Drive Robee by voice. THE WHEELS TURN.

Run:  ~/voice/bin/python voice_drive.py        Stop: say "stop", or Ctrl+C
It starts robot.py itself, then sends it the same letters the phone app sends.
"""
import os
import signal
import socket
import subprocess
import threading

import voice_test

HERE = os.path.dirname(os.path.abspath(__file__))
ROBOT = ["/usr/bin/python3", os.path.join(HERE, "robot.py")]
ADDRESS = ("127.0.0.1", 8888)        # robot.py on this same Pi

# command -> (letters to send, seconds until automatic stop)
MOVES = {
    "FORWARD": ("A", 1.5),
    "BACK": ("B", 1.5),
    "LEFT": ("L", 0.6),
    "RIGHT": ("R", 0.6),
    "FOLLOW": ("ET", None),          # E first, because T alone switches follow on AND off
    "STOP": ("E", None),
}


class Driver:
    """Sends letters to robot.py and makes sure every move ends."""

    def __init__(self):
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.timer = None

    def send(self, letters):
        for letter in letters:
            self.sock.sendto(letter.encode(), ADDRESS)

    def do(self, command):
        if self.timer:
            self.timer.cancel()              # the new command replaces the old one
            self.timer = None
        letters, seconds = MOVES[command]
        self.send(letters)
        if seconds:
            self.timer = threading.Timer(seconds, self.send, "E")
            self.timer.start()


def quit_cleanly(*_):
    raise KeyboardInterrupt


def main():
    signal.signal(signal.SIGHUP, quit_cleanly)       # shell window closed
    signal.signal(signal.SIGTERM, quit_cleanly)
    # own session: Ctrl+C reaches only this program, which then stops robot.py once
    robot = subprocess.Popen(ROBOT, cwd=HERE, stdout=subprocess.DEVNULL, start_new_session=True)
    driver = Driver()
    face = voice_test.Face()
    attention = voice_test.Attention()
    stopped = False                                  # already stopped during this phrase?
    try:
        for text, finished in voice_test.hear():
            if robot.poll() is not None:
                print("robot.py quit, so there is nothing to drive")
                break
            command = attention.command(text, finished)
            if command == "STOP" and not stopped:
                driver.do("STOP")                    # don't wait for the end of the phrase
                stopped = True
                print("STOP", flush=True)
            if finished:
                if text and command != "STOP":
                    print(voice_test.report(text, command), flush=True)
                if command and command != "STOP":
                    driver.do(command)
                stopped = False
            if feeling := voice_test.mood(text, command, finished):
                face.show(feeling)                   # after the wheels: stopping comes first
    except KeyboardInterrupt:
        print("\nstopping")
    finally:
        signal.signal(signal.SIGINT, signal.SIG_IGN)     # let the cleanup finish
        driver.do("STOP")
        if robot.poll() is None:
            robot.send_signal(signal.SIGINT)             # robot.py turns the motors off
            robot.wait(timeout=5)
        face.close()


if __name__ == "__main__":
    main()
