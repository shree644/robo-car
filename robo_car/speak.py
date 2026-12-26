import subprocess
from time import sleep

_proc = None


def say(text, speed=150):
    """Speak without blocking. Returns False if it is still speaking."""
    global _proc
    if _proc is not None and _proc.poll() is None:
        return False
    _proc = subprocess.Popen(["espeak-ng", "-s", str(speed), text],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return True


if __name__ == "__main__":
    say("Hello. I am your robot car.")
    sleep(4)
    say("Person detected. Stopping.")
    sleep(4)