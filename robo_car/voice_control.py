#!/usr/bin/env python3
"""Voice control for the RyRu robo car (offline, Vosk).

Runs on the machine that has the microphone and sends commands to
detect_live.py's web server.

  Mac (default):   python3 voice_control.py
  Pi + Bluetooth:  MIC_BACKEND=parec CAR_URL=http://localhost:8000 python3 voice_control.py

Say:  go / forward / front   back / reverse   left   right   stop
      quit  (stops THIS voice program only; the car keeps running)
"""
import json
import os
import queue
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
CAR_URL = os.environ.get("CAR_URL", "http://raspberrypi.local:8000")
MIC_BACKEND = os.environ.get("MIC_BACKEND", "sounddevice")  # or "parec"
MIC_SOURCE = os.environ.get("MIC_SOURCE")                   # optional (parec)
SAMPLE_RATE = 16000
SETTLE = 0.25   # seconds a non-stop command must stay stable in a partial result


def model_dir():
    name = os.environ.get("VOSK_MODEL", "vosk-model-small-en-us-0.15")
    for base in (os.getcwd(), HERE):
        path = name if os.path.isabs(name) else os.path.join(base, name)
        if os.path.isdir(path):
            return path
    return None


VOCAB = ["go", "forward", "front", "ahead", "back", "backward", "reverse",
         "left", "right", "stop", "halt", "quit", "exit"]


def parse(text):
    """Turn recognised text into a command name, or None.
    Priority: stop, quit, back, left, right, then forward ("go back" is back)."""
    words = set(text.lower().split())
    if words & {"stop", "halt"}:
        return "stop"
    if words & {"quit", "exit"}:
        return "quit"
    if words & {"back", "backward", "reverse"}:
        return "back"
    if "left" in words:
        return "left"
    if "right" in words:
        return "right"
    if words & {"go", "forward", "front", "ahead"}:
        return "forward"
    return None


def send(command, base_url=CAR_URL):
    """Send a command to the car using the system curl. Returns True on success."""
    try:
        out = subprocess.run(
            ["curl", "-s", "-m", "2", "-o", "/dev/null", "-w", "%{http_code}",
             f"{base_url}/cmd/{command}"],
            capture_output=True, text=True, timeout=4)
        if out.stdout.strip() == "200":
            return True
        print(f"  could not reach the car (curl code {out.returncode}, "
              f"http {out.stdout.strip() or 'none'})", flush=True)
    except Exception as exc:
        print(f"  could not reach the car: {exc}", flush=True)
    return False


def chunks_sounddevice():
    """Microphone chunks via sounddevice (Mac)."""
    import sounddevice as sd
    audio = queue.Queue()

    def callback(indata, frames, time_info, status):
        audio.put(bytes(indata))

    with sd.RawInputStream(samplerate=SAMPLE_RATE, blocksize=1600,
                           dtype="int16", channels=1, callback=callback):
        while True:
            yield audio.get()


def chunks_parec():
    """Microphone chunks via parec (PipeWire/PulseAudio on the Pi)."""
    cmd = ["parec", "--rate=16000", "--channels=1", "--format=s16le",
           "--latency-msec=50"]
    if MIC_SOURCE:
        cmd.append(f"--device={MIC_SOURCE}")
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE,
                            stderr=subprocess.DEVNULL)
    try:
        while True:
            data = proc.stdout.read(3200)   # 1600 samples = 100 ms of 16-bit audio
            if not data:
                print("Microphone stream ended. Is the speaker connected in "
                      "headset mode?", flush=True)
                return
            yield data
    finally:
        proc.terminate()


class Router:
    """Decides when to fire a command from Vosk partial and final results.
    'stop' fires immediately; others fire once stable for SETTLE seconds
    or when the phrase is final. Nothing fires twice for one phrase."""

    def __init__(self):
        self.fired = None
        self.pending = None   # (command, first_seen_time)

    def on_partial(self, text, now):
        cmd = parse(text)
        if cmd in ("stop", "quit"):
            return self._fire(cmd)
        if cmd is None:
            self.pending = None
            return None
        if self.pending and self.pending[0] == cmd:
            if now - self.pending[1] >= SETTLE:
                return self._fire(cmd)
        else:
            self.pending = (cmd, now)
        return None

    def on_final(self, text):
        cmd = parse(text)
        result = self._fire(cmd) if cmd else None
        self.fired = None       # new phrase starts fresh
        self.pending = None
        return result

    def _fire(self, cmd):
        if cmd == self.fired:
            return None
        self.fired = cmd
        return cmd


def main():
    from vosk import KaldiRecognizer, Model, SetLogLevel

    path = model_dir()
    if path is None:
        sys.exit("Vosk model folder not found. Put 'vosk-model-small-en-us-0.15' "
                 "next to this script or in the current folder.")
    SetLogLevel(-1)
    model = Model(path)
    # grammar limits recognition to our few words, so it is fast and accurate
    rec = KaldiRecognizer(model, SAMPLE_RATE, json.dumps(VOCAB + ["[unk]"]))

    source = chunks_parec() if MIC_BACKEND == "parec" else chunks_sounddevice()
    print(f"Listening ({MIC_BACKEND})... car at {CAR_URL}. "
          "Say: go, back, left, right, stop. Say 'quit' to exit.", flush=True)
    router = Router()
    try:
        for data in source:
            if rec.AcceptWaveform(data):
                text = json.loads(rec.Result()).get("text", "")
                command = router.on_final(text)
            else:
                text = json.loads(rec.PartialResult()).get("partial", "")
                command = router.on_partial(text, time.time())
            if command is None:
                continue
            print(f"heard '{text}' -> {command}", flush=True)
            if command == "quit":
                break
            send(command)
    except KeyboardInterrupt:
        pass
    finally:
        source.close()
    print("Voice control stopped.")


if __name__ == "__main__":
    main()