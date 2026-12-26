"""Startup sound + intro for the RyRu robo car."""
import os
import subprocess
import wave

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
BOOM_FILE = os.path.join(HERE, "startup_sound.mp3")
INTRO_TEXT = "Hello. I am your RyRu robo car. Ready to roll."
RATE = 44100


def make_boom(path=BOOM_FILE):
    """Generate a deep 'boom': falling sine sweep + short noise thump."""
    t = np.linspace(0, 1.2, int(RATE * 1.2), endpoint=False)
    freq = 40 + 110 * np.exp(-t * 6)              # sweeps ~150 Hz down to 40 Hz
    phase = 2 * np.pi * np.cumsum(freq) / RATE
    tone = np.sin(phase) * np.exp(-t * 3.5)
    rng = np.random.default_rng(1)
    thump = rng.normal(0, 1, t.size) * np.exp(-t * 25) * 0.4
    sound = tone + thump
    sound = sound / np.max(np.abs(sound)) * 0.9
    silence = np.zeros(int(RATE * 0.4))           # lead-in so the speaker wakes up
    data = np.concatenate([silence, sound])
    pcm = (data * 32767).astype(np.int16)
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(pcm.tobytes())


def intro():
    """Play boom, then speak the intro. Blocks until finished (fine at startup)."""
    if not os.path.exists(BOOM_FILE):
        make_boom()
    subprocess.run(["pw-play", BOOM_FILE],
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    subprocess.run(["espeak-ng", "-s", "145", INTRO_TEXT],
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


if __name__ == "__main__":
    intro()
