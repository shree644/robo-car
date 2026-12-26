import cv2
import numpy as np
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from time import sleep, monotonic
from picamera2 import Picamera2
from libcamera import Transform
from gpiozero import Motor

# ---------------- Settings ----------------
DRY_RUN = False            # True = wheels do NOT move
DARK_LINE = True
THRESH = 70
ROI_TOP = 0.5
MIN_AREA = 800

BASE_SPEED = 0.5
STEER_GAIN = 0.6
STEER_SIGN = 1            # use the value that worked for you
MIN_SPEED = 0.35
LEFT_TRIM = 1.0
RIGHT_TRIM = 1.0
LOST_TIMEOUT = 0.4        # keep the last command this long
RECOVER = True            # swing toward the last-seen side when the line is lost
RECOVER_SPEED = 0.4
RECOVER_TIME = 1.0        # then stop if still lost

PORT = 8000
STREAM_EVERY = 2          # send every Nth frame
JPEG_QUALITY = 60
# -------------------------------------------

KERNEL = np.ones((5, 5), np.uint8)
left = Motor(forward=5, backward=6)
right = Motor(forward=13, backward=19)

# ---------- live stream ----------
latest_jpeg = None
cond = threading.Condition()

class StreamHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/":
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.end_headers()
            self.wfile.write(b"<html><body style='background:#111;margin:0'>"
                             b"<img src='/stream' style='width:100%;max-width:900px'></body></html>")
            return
        if self.path != "/stream":
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=FRAME")
        self.end_headers()
        try:
            while True:
                with cond:
                    cond.wait(timeout=2)
                    jpg = latest_jpeg
                if jpg is None:
                    continue
                self.wfile.write(b"--FRAME\r\nContent-Type: image/jpeg\r\nContent-Length: "
                                 + str(len(jpg)).encode() + b"\r\n\r\n")
                self.wfile.write(jpg)
                self.wfile.write(b"\r\n")
        except (BrokenPipeError, ConnectionResetError):
            pass

    def log_message(self, *args):
        pass

server = ThreadingHTTPServer(("0.0.0.0", PORT), StreamHandler)
threading.Thread(target=server.serve_forever, daemon=True).start()

# ---------- camera ----------
cam = Picamera2()
cam.configure(cam.create_preview_configuration(
    main={"size": (640, 480), "format": "RGB888"},
    transform=Transform(hflip=True, vflip=True)))
cam.start()
sleep(1)

def find_line(frame):
    h, w = frame.shape[:2]
    top = int(h * ROI_TOP)
    gray = cv2.cvtColor(frame[top:, :], cv2.COLOR_BGR2GRAY)
    gray = cv2.GaussianBlur(gray, (7, 7), 0)
    mode = cv2.THRESH_BINARY_INV if DARK_LINE else cv2.THRESH_BINARY
    _, mask = cv2.threshold(gray, THRESH, 255, mode)
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, KERNEL)
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, KERNEL)
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if contours:
        best = max(contours, key=cv2.contourArea)
        if cv2.contourArea(best) >= MIN_AREA:
            m = cv2.moments(best)
            cx = m["m10"] / m["m00"]
            cy = m["m01"] / m["m00"] + top
            return (cx - w / 2) / (w / 2), int(cx), int(cy), mask, top
    return None, None, None, mask, top

def set_motor(motor, value, trim):
    value = max(0.0, min(1.0, value))
    if value <= 0:
        motor.stop()
    else:
        value = MIN_SPEED + value * (1 - MIN_SPEED)
        motor.forward(min(1.0, value * trim))

def drive(l, r):
    if DRY_RUN:
        return
    set_motor(left, l, LEFT_TRIM)
    set_motor(right, r, RIGHT_TRIM)

def publish(frame, mask, top, cx, cy, status):
    global latest_jpeg
    h, w = frame.shape[:2]
    view = frame.copy()
    cv2.line(view, (0, top), (w, top), (255, 0, 0), 2)
    cv2.line(view, (w // 2, top), (w // 2, h), (0, 255, 0), 2)
    if cx is not None:
        cv2.circle(view, (cx, cy), 10, (0, 0, 255), -1)
    cv2.putText(view, status, (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 255, 255), 2)
    mask_bgr = cv2.cvtColor(mask, cv2.COLOR_GRAY2BGR)
    combined = np.vstack([view, mask_bgr])
    ok, buf = cv2.imencode(".jpg", combined, [cv2.IMWRITE_JPEG_QUALITY, JPEG_QUALITY])
    if ok:
        with cond:
            latest_jpeg = buf.tobytes()
            cond.notify_all()

last_seen = monotonic()
last_offset = 0.0
count = 0
status = "starting"
print(f"Live view: http://raspberrypi.local:{PORT}")

try:
    while True:
        frame = cam.capture_array()
        offset, cx, cy, mask, top = find_line(frame)
        now = monotonic()

        if offset is not None:
            last_seen = now
            last_offset = offset
            steer = STEER_GAIN * offset * STEER_SIGN
            l = BASE_SPEED + steer
            r = BASE_SPEED - steer
            drive(l, r)
            status = f"offset {offset:+.2f}  L={max(0, min(1, l)):.2f} R={max(0, min(1, r)):.2f}"
        else:
            lost_for = now - last_seen
            if lost_for <= LOST_TIMEOUT:
                status = "line lost (holding)"
            elif RECOVER and lost_for <= LOST_TIMEOUT + RECOVER_TIME:
                direction = STEER_SIGN * (1 if last_offset >= 0 else -1)
                if direction > 0:
                    drive(RECOVER_SPEED, 0)
                else:
                    drive(0, RECOVER_SPEED)
                status = "SEARCHING"
            else:
                drive(0, 0)
                status = "LINE LOST - stopped"

        count += 1
        if count % STREAM_EVERY == 0:
            publish(frame, mask, top, cx, cy, status)
        if count % 10 == 0:
            print(status)
        sleep(0.02)
except KeyboardInterrupt:
    pass
finally:
    left.stop()
    right.stop()
    cam.stop()
    server.shutdown()
    print("stopped")