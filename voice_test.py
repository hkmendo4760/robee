"""Voice test: listen to the USB mic and print the command Robee heard.

Run:  ~/voice/bin/python voice_test.py             Stop: Ctrl+C
      ~/voice/bin/python voice_test.py some.wav    use a recording (16 kHz mono)
The wheels never turn: this file does not touch the motors.
"""
import json
import os
import re
import subprocess
import sys
import time

import vosk

from face import Face

MODEL = os.path.expanduser("~/voice/vosk-model-small-en-us-0.15")
RATE = 16000                         # samples per second
CHUNK = 4000                         # bytes per bite: 2000 samples = 1/8 second

NAME = "robby"                       # the model knows "robby" but not "robee": same sound
COMMANDS = {                         # what you say -> what Robee should do
    "go forward": "FORWARD",
    "go back": "BACK",
    "turn left": "LEFT",
    "turn right": "RIGHT",
    "follow me": "FOLLOW",
    "stop": "STOP",
}
# the only phrases Vosk listens for; anything else becomes [unk] (unknown)
PHRASES = [NAME, "hey " + NAME, *COMMANDS, "[unk]"]
WAIT = 3                             # seconds Robee keeps listening after you say only its name


def to_command(text):
    """Turn heard words into a command, or None. STOP works without the name."""
    if "stop" in text.split():
        return "STOP"
    if NAME not in text.split():
        return None                          # not talking to Robee
    after_name = text.split(NAME, 1)[1].strip()
    return COMMANDS.get(after_name)


class Attention:
    """Remembers the name, so "Hey Robee" ... pause ... "go forward" still works."""

    def __init__(self):
        self.called = float("-inf")          # when you last said only the name
        self.began = None                    # when the current phrase started

    def command(self, text, finished):
        """Like to_command, but the name may have come in the phrase before."""
        now = time.monotonic()
        if text and self.began is None:
            self.began = now
        command = to_command(text)
        if not finished:
            return command
        if command is None and text and self.began - self.called < WAIT:
            command = to_command(NAME + " " + text)      # as if you had said the name again
        if command:
            self.called = float("-inf")      # one name, one command
        elif text.split()[-1:] == [NAME]:
            self.called = now
        self.began = None
        return command


def find_mic():
    """Return the first microphone the Pi lists, so any USB mic works."""
    listing = subprocess.run(["arecord", "-l"], capture_output=True, text=True).stdout
    match = re.search(r"^card \d+: (\S+) \[", listing, re.MULTILINE)
    if not match:
        raise SystemExit("No microphone found. Plug one in and check: arecord -l")
    return "plughw:" + match.group(1)


def spell(text):
    """Show the name the way we spell it."""
    return text.replace(NAME, "robee")


def report(text, command):
    """One line for the screen: what was heard and what it means."""
    nothing = "(listening)" if text.split()[-1:] == [NAME] else "(ignored)"
    return f"heard: {spell(text):28} -> {command or nothing}"


def mood(text, command, finished):
    """Which face to show, or None to leave the face alone."""
    if command and (finished or command == "STOP"):
        return command
    if finished:
        return "LISTEN" if text.split()[-1:] == [NAME] else "REST" if text else None
    return "LISTEN" if NAME in text.split() else None


def hear(wav=None):
    """Yield (text, finished) as you talk. finished is True once you pause."""
    vosk.SetLogLevel(-1)                     # hide Vosk's startup chatter
    print("Loading the model...", flush=True)
    ears = vosk.KaldiRecognizer(vosk.Model(MODEL), RATE, json.dumps(PHRASES))
    mic = None
    if wav:
        sound = open(wav, "rb")
        sound.read(44)                       # skip the WAV header
    else:
        mic = subprocess.Popen(["arecord", "-q", "-D", find_mic(), "-f", "S16_LE", "-r", str(RATE),
                                "-c", "1", "-t", "raw"], stdout=subprocess.PIPE)
        sound = mic.stdout
    print('Listening. Say "Hey Robee, go forward". Ctrl+C stops.', flush=True)
    try:
        while data := sound.read(CHUNK):
            if ears.AcceptWaveform(data):    # True when you pause: the phrase is done
                yield json.loads(ears.Result())["text"], True
            else:                            # still talking: best guess so far
                yield json.loads(ears.PartialResult())["partial"], False
        yield json.loads(ears.FinalResult())["text"], True
    finally:
        if mic:
            mic.terminate()


def main():
    attention = Attention()
    face = Face()
    try:
        for text, finished in hear(*sys.argv[1:2]):
            command = attention.command(text, finished)
            if feeling := mood(text, command, finished):
                face.show(feeling)
            if text and finished:
                print(report(text, command), flush=True)
    except KeyboardInterrupt:
        print("\ndone")
    finally:
        face.close()


if __name__ == "__main__":
    main()
