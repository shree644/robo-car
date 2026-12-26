#!/usr/bin/env python3
"""RyRu robo car: live YOLO detection + spoken decisions + typed/web commands.

Run:  cd ~/robotics && ~/yolo-env/bin/python3 robo_car/detect_live.py

Commands (type in this terminal, or use the buttons / arrow keys at
http://raspberrypi.local:8000):
    go | forward | front | f      drive forward for MOVE_TIME seconds
    back | backward | reverse | b drive backward
    left | l / right | r          turn for TURN_TIME seconds
    stop | halt | s | x           stop now
    quit | exit | q               shut down

Safety: forward is blocked when the camera sees a person close
(decision STOP) and slowed when furniture is close (decision SLOW).
DRY_RUN=True prints what it WOULD do without moving the wheels.
"""
import os
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

# ----------------------------- settings ---------------------------------
DRY_RUN = False            # set False to actually drive the wheels
MODEL = "yolo11n_ncnn_model"
CONF = 0.4
IMGSZ = 320
PORT = 8000

# L293D inputs (BCM numbers): left motor IN1/IN2, right motor IN3/IN4
LEFT_FWD, LEFT_BACK = 5, 6
RIGHT_FWD, RIGHT_BACK = 13, 19

SPEED = 0.6               # base drive speed 0..1
MIN_SPEED = 0.35          # DC motors stall below this PWM
LEFT_TRIM = 1.0
RIGHT_TRIM = 1.0
SLOW_FACTOR = 0.6         # speed multiplier when decision is SLOW
MOVE_TIME = 3.0           # seconds a forward/back command runs
TURN_TIME = 0.8           # seconds a left/right command runs

PERSON_STOP_SIZE = 0.5    # person box height / frame height
FURNITURE_SLOW_SIZE = 0.6

CATEGORIES = {
    "people": {"person"},
    "animal": {"bird", "cat", "dog", "horse", "sheep", "cow", "elephant",
               "bear", "zebra", "giraffe"},
    "vehicle": {"bicycle", "car", "motorcycle", "airplane", "bus", "train",
                "truck", "boat"},
    "furniture": {"chair", "couch", "bed", "dining table", "toilet", "bench"},
    "food & drink": {"bottle", "wine glass", "cup", "fork", "knife", "spoon",
                     "bowl", "banana", "apple", "sandwich", "orange",
                     "broccoli", "carrot", "hot dog", "pizza", "donut",
                     "cake"},
    "electronics": {"tv", "laptop", "mouse", "remote", "keyboard",
                    "cell phone", "microwave", "oven", "toaster",
                    "refrigerator"},
}

ALIASES = {
    "go": "forward", "forward": "forward", "front": "forward",
    "ahead": "forward", "f": "forward",
    "back": "back", "backward": "back", "reverse": "back", "b": "back",
    "left": "left", "l": "left",
    "right": "right", "r": "right",
    "stop": "stop", "halt": "stop", "s": "stop", "x": "stop",
    "quit": "quit", "exit": "quit", "q": "quit",
}

# (left wheel, right wheel) direction for each command
WHEELS = {
    "forward": (1, 1),
    "back": (-1, -1),
    "left": (-1, 1),
    "right": (1, -1),
    "stop": (0, 0),
}

QUIT = threading.Event()


# ----------------------------- perception -------------------------------
def categorize(result, frame_height):
    """Return {category: [(name, conf, size), ...]} for one YOLO result."""
    found = {}
    names = result.names
    for box in result.boxes:
        name = names[int(box.cls[0])]
        conf = float(box.conf[0])
        x1, y1, x2, y2 = box.xyxy[0].tolist()
        size = (y2 - y1) / frame_height
        for category, members in CATEGORIES.items():
            if name in members:
                found.setdefault(category, []).append((name, conf, size))
                break
        else:
            found.setdefault("other", []).append((name, conf, size))
    return found


def decide(found):
    for name, conf, size in found.get("people", []):
        if size > PERSON_STOP_SIZE:
            return "STOP: person close"
    for name, conf, size in found.get("furniture", []):
        if size > FURNITURE_SLOW_SIZE:
            return "SLOW: furniture ahead"
    return "GO"


# ----------------------------- driving ----------------------------------
class Commander:
    """Holds the current command and turns it into wheel movement."""

    def __init__(self):
        self.lock = threading.Lock()
        self.cmd = "stop"
        self.until = 0.0
        self.status = "stop"
        self.left = self.right = None
        if not DRY_RUN:
            from gpiozero import Motor
            self.left = Motor(forward=LEFT_FWD, backward=LEFT_BACK)
            self.right = Motor(forward=RIGHT_FWD, backward=RIGHT_BACK)

    def set(self, text):
        """Accept a command word. Returns the command name, or None."""
        name = ALIASES.get(text.strip().lower())
        if name is None:
            return None
        if name == "quit":
            QUIT.set()
            return name
        duration = {"forward": MOVE_TIME, "back": MOVE_TIME,
                    "left": TURN_TIME, "right": TURN_TIME, "stop": 0.0}[name]
        with self.lock:
            self.cmd = name
            self.until = time.time() + duration
        return name

    def _drive_motor(self, motor, value, trim):
        if motor is None:
            return
        mag = abs(value)
        if mag <= 0:
            motor.stop()
            return
        mag = MIN_SPEED + mag * (1 - MIN_SPEED)
        mag = min(1.0, mag * trim)
        if value > 0:
            motor.forward(mag)
        else:
            motor.backward(mag)

    def update(self, decision):
        """Call every loop. Applies the active command with safety rules."""
        with self.lock:
            if self.cmd != "stop" and time.time() > self.until:
                self.cmd = "stop"
            cmd = self.cmd
        scale = 1.0
        status = cmd
        if cmd == "forward":
            if decision.startswith("STOP"):
                cmd, status = "stop", "BLOCKED (person close)"
            elif decision.startswith("SLOW"):
                scale, status = SLOW_FACTOR, "forward (slow)"
        lw, rw = WHEELS[cmd]
        self._drive_motor(self.left, lw * SPEED * scale, LEFT_TRIM)
        self._drive_motor(self.right, rw * SPEED * scale, RIGHT_TRIM)
        if status != self.status:
            self.status = status
            tag = "[DRY RUN] " if DRY_RUN else ""
            print(f"{tag}drive: {status}", flush=True)
        return status

    def shutdown(self):
        for m in (self.left, self.right):
            if m is not None:
                m.stop()
                m.close()


# ----------------------------- web stream -------------------------------
class FrameBuffer:
    def __init__(self):
        self.cond = threading.Condition()
        self.jpeg = None

    def update(self, jpeg):
        with self.cond:
            self.jpeg = jpeg
            self.cond.notify_all()


PAGE = b"""<!doctype html><html><head><meta name=viewport content="width=device-width,initial-scale=1">
<title>RyRu robo car</title>
<style>body{font-family:sans-serif;background:#111;color:#eee;text-align:center}
img{max-width:100%;border-radius:8px}
button{font-size:1.4rem;margin:4px;padding:14px 22px;border-radius:10px;border:0}
.stop{background:#c0392b;color:#fff}</style></head><body>
<h2>RyRu robo car</h2><img src="/stream"><br>
<button onclick="c('forward')">&#9650; Go</button><br>
<button onclick="c('left')">&#9664; Left</button>
<button class="stop" onclick="c('stop')">Stop</button>
<button onclick="c('right')">Right &#9654;</button><br>
<button onclick="c('back')">&#9660; Back</button>
<p>Arrow keys also work. Space = stop.</p>
<script>
function c(n){fetch('/cmd/'+n);}
document.addEventListener('keydown',e=>{
 const m={ArrowUp:'forward',ArrowDown:'back',ArrowLeft:'left',ArrowRight:'right',' ':'stop'};
 if(m[e.key]){c(m[e.key]);e.preventDefault();}});
</script></body></html>"""


def make_handler(frames, commander):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def _text(self, code, body):
            data = body.encode()
            self.send_response(code)
            self.send_header("Content-Type", "text/plain")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            if self.path in ("/", "/index.html"):
                self.send_response(200)
                self.send_header("Content-Type", "text/html")
                self.send_header("Content-Length", str(len(PAGE)))
                self.end_headers()
                self.wfile.write(PAGE)
            elif self.path.startswith("/cmd/"):
                name = commander.set(self.path[len("/cmd/"):])
                if name is None:
                    self._text(400, "unknown command")
                else:
                    self._text(200, name)
            elif self.path == "/stream":
                self.send_response(200)
                self.send_header("Content-Type",
                                 "multipart/x-mixed-replace; boundary=FRAME")
                self.end_headers()
                try:
                    while not QUIT.is_set():
                        with frames.cond:
                            frames.cond.wait(timeout=2)
                            jpeg = frames.jpeg
                        if jpeg is None:
                            continue
                        self.wfile.write(b"--FRAME\r\nContent-Type: image/jpeg\r\n")
                        self.wfile.write(
                            f"Content-Length: {len(jpeg)}\r\n\r\n".encode())
                        self.wfile.write(jpeg)
                        self.wfile.write(b"\r\n")
                except (BrokenPipeError, ConnectionResetError):
                    pass
            else:
                self._text(404, "not found")

    return Handler


def stdin_listener(commander):
    """Read typed commands from the terminal."""
    for line in sys.stdin:
        word = line.strip()
        if not word:
            continue
        name = commander.set(word)
        if name is None:
            print(f"unknown command '{word}'. Try: go, back, left, right, stop, quit",
                  flush=True)
        else:
            print(f"command: {name}", flush=True)
        if QUIT.is_set():
            break


# ----------------------------- main -------------------------------------
def main():
    import cv2
    from libcamera import Transform
    from picamera2 import Picamera2
    from ultralytics import YOLO

    here = os.path.dirname(os.path.abspath(__file__))
    sys.path.insert(0, here)
    from speak import say
    from startup import intro

    commander = Commander()
    frames = FrameBuffer()
    server = ThreadingHTTPServer(("0.0.0.0", PORT),
                                 make_handler(frames, commander))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    threading.Thread(target=stdin_listener, args=(commander,),
                     daemon=True).start()

    print("Loading model...", flush=True)
    model = YOLO(MODEL, task="detect")

    picam2 = Picamera2()
    config = picam2.create_video_configuration(
        main={"size": (640, 480), "format": "RGB888"},
        transform=Transform(hflip=True, vflip=True))
    picam2.configure(config)
    picam2.start()

    print(f"Live view + buttons: http://raspberrypi.local:{PORT}", flush=True)
    print("Type: go, back, left, right, stop, quit", flush=True)
    print("DRY RUN: wheels will NOT move" if DRY_RUN else "LIVE: wheels ON",
          flush=True)
    intro()

    last_spoken = None
    last_print = time.time()
    frames_count = 0
    try:
        while not QUIT.is_set():
            frame = picam2.capture_array()
            result = model(frame, imgsz=IMGSZ, conf=CONF, verbose=False)[0]
            found = categorize(result, frame.shape[0])
            decision = decide(found)
            status = commander.update(decision)

            if decision != last_spoken:
                if decision.startswith("STOP"):
                    spoken = say("Person close. Stopping.")
                elif decision.startswith("SLOW"):
                    spoken = say("Furniture ahead. Slowing down.")
                else:
                    spoken = say("Path clear.")
                if spoken:
                    last_spoken = decision

            annotated = result.plot()
            cv2.putText(annotated, f"{decision} | {status}", (10, 25),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 255), 2)
            ok, buf = cv2.imencode(".jpg", annotated,
                                   [cv2.IMWRITE_JPEG_QUALITY, 80])
            if ok:
                frames.update(buf.tobytes())

            frames_count += 1
            now = time.time()
            if now - last_print >= 1.0:
                fps = frames_count / (now - last_print)
                summary = ", ".join(
                    f"{cat}: " + "/".join(n for n, _, _ in items)
                    for cat, items in found.items()) or "nothing"
                print(f"{fps:4.1f} FPS | {summary} | camera: {decision} | drive: {status}", flush=True)
                frames_count = 0
                last_print = now
    except KeyboardInterrupt:
        pass
    finally:
        QUIT.set()
        commander.shutdown()
        picam2.stop()
        server.shutdown()
        print("Stopped.", flush=True)


if __name__ == "__main__":
    main()