"""RyRu smart driving: the sensor measures distance, the camera says what is ahead.

People, cats and dogs: stop and wait.   Chairs and other things: go around.
Live picture and stop button: http://raspberrypi.local:8000
"""
import csv
import os
import signal
import subprocess
import threading
import warnings
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from time import monotonic, sleep

os.environ.setdefault("OMP_NUM_THREADS", "2")   # keep two cores free for the car

from gpiozero import AngularServo, DistanceSensor, Motor, PWMSoftwareFallback

warnings.simplefilter("ignore", PWMSoftwareFallback)   # pigpio does not run on a Pi 5

# ---- Settings you can change ----
SPEED = 0.8        # normal speed, 0 to 1
SLOW = 0.65        # speed near things. Raise it if the wheels hum
TURN_SPEED = 1.0   # speed for turning on the spot
LEFT_TRIM = 1.0    # car drifts right? lower this a little, e.g. 0.9
RIGHT_TRIM = 1.0   # car drifts left? lower this a little, e.g. 0.9
STOP_CM = 30       # stop when something in front is closer than this
LOOK_CM = 100      # look left and right when something in front is closer than this
OPEN_CM = 60       # a direction counts as open only with this much space
TURN_90 = 0.5      # seconds the car needs for a 90 degree turn on the spot
BACK_TIME = 0.6    # seconds for each reverse
MAX_RUN = 120      # the car stops by itself after this many seconds

# ---- Camera settings ----
MODEL = Path.home() / "robotics" / "yolo11n_ncnn_model"
CONF = 0.45        # how sure it must be, 0 to 1. Lower finds more, but makes more mistakes
CAMERA_FPS = 8     # enough for this speed, and leaves power for the sensor and motors
CLOSE_LINE = 0.75  # the yellow line in the live picture (0 = top, 1 = bottom).
                   # Something counts as close only when its bottom is below this line
PERSON_CM = 120    # also wait for a person when the sensor measures less than this
PERSON_WAIT = 8    # seconds to wait for a person before going around
WAIT_FOR = {"person", "cat", "dog"}
GO_AROUND = {"chair", "couch", "bed", "dining table", "bench", "toilet", "potted plant",
             "suitcase", "backpack", "tv", "laptop", "refrigerator", "bicycle"}

LEFT_SIGN = 1      # change to -1 if the sensor looks the wrong way
OFFSET = 0         # small correction if the sensor is not quite straight
GLANCE = 55        # how far it looks to each side, in degrees
GLANCE_TIME = 0.4  # seconds for each look
SCAN = (75, 50, 25, 0, -25, -50, -75)   # full scan when stopped, left to right

servo = AngularServo(18, initial_angle=OFFSET, min_angle=-90, max_angle=90,
                     min_pulse_width=0.0006, max_pulse_width=0.0024)
sensor = DistanceSensor(echo=24, trigger=23, max_distance=2, queue_len=3)   # middle of 3 readings
left = Motor(forward=5, backward=6)
right = Motor(forward=13, backward=19)

began = monotonic()
rows = []
wheels = [0, 0]
view = {"left": 200, "front": 200, "right": 200}   # latest distances in cm


class Eyes:
    """Watches the camera in the background and remembers what is in the way."""

    def __init__(self):
        self.person = False        # someone close, right in front
        self.thing = None          # name of a thing in the way
        self.side = None           # the free side to pass it, or None if it fills the view
        self.words = "nothing"     # everything it sees, and how low its bottom edge is
        self.paused = False        # True while the sensor head moves
        self.updated = 0
        self.error = None
        self.jpeg = None
        self.new_picture = threading.Condition()
        self.person_count = self.thing_count = 0
        self.person_at = self.thing_at = 0

    def update(self, boxes):
        """boxes: (name, left, top, right, bottom), each side from 0 to 1."""
        now = monotonic()
        person, thing = False, None
        for name, x1, y1, x2, y2 in boxes:
            if x1 > 0.65 or x2 < 0.35:           # off to the side, not in the way
                continue
            if name in WAIT_FOR:
                if y2 >= CLOSE_LINE or (y2 - y1 > 0.5 and view["front"] < PERSON_CM):
                    person = True
            elif name in GO_AROUND and y2 >= CLOSE_LINE:
                if thing is None or y2 > thing[1]:         # lowest edge = closest
                    side = "right" if (x1 + x2) / 2 < 0.5 else "left"
                    thing = (name, y2, None if x2 - x1 > 0.7 else side)

        # Believe it after 3 pictures in a row, and forget it only after a short while
        self.person_count = self.person_count + 1 if person else 0
        if person:
            self.person_at = now
        if self.person_count >= 3:
            self.person = True
        elif now - self.person_at > 1:
            self.person = False

        self.thing_count = self.thing_count + 1 if thing else 0
        if thing:
            self.thing_at = now
        if self.thing_count >= 3:
            self.side, self.thing = thing[2], thing[0]
        elif now - self.thing_at > 0.4:
            self.thing = None

        self.words = " ".join(sorted(f"{b[0].replace(' ', '-')}:{b[4]:.2f}"
                                     for b in boxes)) or "nothing"
        self.updated = now

    def watch(self):
        """Runs in the background: take a picture, find things, repeat."""
        try:
            import cv2
            from libcamera import Transform
            from picamera2 import Picamera2
            from ultralytics import YOLO

            model = YOLO(str(MODEL), task="detect")
            camera = Picamera2()
            camera.configure(camera.create_video_configuration(
                main={"size": (640, 480), "format": "RGB888"},
                transform=Transform(hflip=True, vflip=True)))   # camera is mounted upside down
            camera.start()
            while True:
                if self.paused:                  # give the servo a clean signal
                    self.updated = monotonic()
                    sleep(0.02)
                    continue
                started = monotonic()
                picture = camera.capture_array()
                height, width = picture.shape[:2]
                result = model(picture, imgsz=320, conf=CONF, verbose=False)[0]
                boxes = []
                for box in result.boxes:
                    x1, y1, x2, y2 = box.xyxy[0].tolist()
                    boxes.append((result.names[int(box.cls[0])],
                                  x1 / width, y1 / height, x2 / width, y2 / height))
                self.update(boxes)
                text = "WAIT" if self.person else f"AVOID {self.thing}" if self.thing else "CLEAR"
                shown = result.plot()
                line = int(CLOSE_LINE * height)
                cv2.line(shown, (0, line), (width, line), (0, 255, 255), 2)
                cv2.putText(shown, f"{text} | front {view['front']:.0f} cm", (10, 28),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 255, 255), 2)
                good, data = cv2.imencode(".jpg", shown, [cv2.IMWRITE_JPEG_QUALITY, 70])
                if good:
                    with self.new_picture:
                        self.jpeg = data.tobytes()
                        self.new_picture.notify_all()
                sleep(max(0.01, 1 / CAMERA_FPS - (monotonic() - started)))
        except Exception as problem:
            self.error = problem


class WebPage(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def do_GET(self):
        try:
            if self.path == "/stream":
                self.send_response(200)
                self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=FRAME")
                self.end_headers()
                while True:
                    with eyes.new_picture:
                        eyes.new_picture.wait(timeout=2)
                        jpeg = eyes.jpeg
                    if jpeg:
                        self.wfile.write(b"--FRAME\r\nContent-Type: image/jpeg\r\n\r\n"
                                         + jpeg + b"\r\n")
            body = (b"<meta name=viewport content='width=device-width'><title>RyRu</title>"
                    b"<body style='font-family:sans-serif;text-align:center;background:#111'>"
                    b"<img src=/stream style='max-width:100%'><br>"
                    b"<button onclick=\"fetch('/stop')\" style='font-size:2rem;padding:20px 60px;"
                    b"background:#c0392b;color:#fff;border:0;border-radius:12px'>STOP</button>")
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.end_headers()
            self.wfile.write(b"stopping" if self.path == "/stop" else body)
            if self.path == "/stop":
                os.kill(os.getpid(), signal.SIGTERM)
        except OSError:
            pass                       # the browser was closed


def say(text):
    """Speak in the background. The car keeps working without a speaker."""
    try:
        subprocess.Popen(["espeak-ng", "-s", "150", text],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        pass


eyes = Eyes()
ignore_person_until = 0
looks = []                         # True for each look where all three distances matched
last_side = []


def log(action, detail=""):
    """Print one line and keep it for the log file."""
    now = monotonic() - began
    rows.append([f"{now:.2f}", action, *(f"{view[k]:.0f}" for k in view),
                 f"{wheels[0]:.2f}", f"{wheels[1]:.2f}", detail, eyes.words])
    print(f"{now:6.2f}s {action:<8} L{view['left']:4.0f} F{view['front']:4.0f} "
          f"R{view['right']:4.0f} | wheels {wheels[0]:+.2f} {wheels[1]:+.2f} {detail} [{eyes.words}]")


def drive(left_speed, right_speed):
    wheels[:] = left_speed, right_speed
    left.value = left_speed * LEFT_TRIM
    right.value = right_speed * RIGHT_TRIM


def look(angle, wait):
    """Point the sensor (plus is left), wait, and return the distance in cm."""
    eyes.paused = True                   # the camera rests, so the servo moves cleanly
    servo.angle = angle * LEFT_SIGN + OFFSET
    sleep(wait)
    cm = distance()
    eyes.paused = False
    return cm


def distance():
    """Distance in cm. Below 2 cm is impossible for this sensor, so read again."""
    for _ in range(5):
        cm = sensor.distance * 100
        if cm >= 2:
            return cm
        sleep(0.06)
    return 2


def full_scan():
    """Stand still and measure seven directions."""
    drive(0, 0)
    space = {}
    for number, angle in enumerate(SCAN):
        space[angle] = look(angle, 0.5 if number == 0 else 0.28)
    look(0, 0.3)
    view.update(left=space[50], front=space[0], right=space[-50])
    log("SCAN", " ".join(f"{a}:{d:.0f}" for a, d in space.items()))
    return space


def best_angle(space):
    """Smallest turn that leads to open space, or None if nothing is open."""
    good = []
    for number, angle in enumerate(SCAN):
        beside = [space[a] for a in SCAN[max(0, number - 1):number + 2]]
        if space[angle] >= OPEN_CM and min(beside) >= STOP_CM:   # wide enough for the car
            good.append((abs(angle) - min(space[angle], 150) / 10, angle))
    return min(good)[1] if good else None


def turn(angle, power=TURN_SPEED):
    """Turn on the spot by about this many degrees (plus is left)."""
    way = 1 if angle > 0 else -1
    drive(-way * power, way * power)
    log("TURN", f"{abs(angle)} degrees {'left' if way > 0 else 'right'}")
    sleep(max(0.12, abs(angle) / 90 * TURN_90))
    drive(0, 0)
    sleep(0.2)


def back_up():
    drive(-1, -1)
    log("BACK")
    sleep(BACK_TIME)
    drive(0, 0)
    sleep(0.2)


def glance():
    """Slow down, look left and right once, and return the side with more space."""
    drive(SLOW, SLOW)
    view["left"] = look(GLANCE, GLANCE_TIME)
    view["right"] = look(-GLANCE, GLANCE_TIME)
    view["front"] = look(0, GLANCE_TIME)
    servo.detach()                       # eyes front, servo quiet
    looks.append(max(view.values()) - min(view.values()) <= 12)
    if abs(view["left"] - view["right"]) < 10 and last_side:
        side = last_side[0]              # no real difference: do not switch sides
    else:
        side = "left" if view["left"] >= view["right"] else "right"
    last_side[:] = [side]
    log("LOOK", f"more space on the {side}")
    return side


def curve(side, least=0):
    """Bend toward one side. The closer the thing in front, the sharper the bend."""
    strength = min(1, max(least, (LOOK_CM - view["front"]) / (LOOK_CM - STOP_CM)))
    outer, inner = min(1, SLOW + 0.2), SLOW * (0.7 - 0.5 * strength)
    drive(*((inner, outer) if side == "left" else (outer, inner)))


def wait_for_person(end):
    """Stand still until the way is free. False if the person stays too long."""
    drive(0, 0)
    say("Hello! I will wait.")
    log("WAIT", "person ahead")
    since = monotonic()
    while eyes.person and monotonic() < end:
        if monotonic() - since > PERSON_WAIT:
            return False
        sleep(0.1)
    say("Thank you.")
    log("WAIT", "way is free")
    return True


def cruise(end):
    """Drive with eyes front. Return why it stopped: blocked, stuck, person, camera or time."""
    view["front"] = look(0, 0.3)
    servo.detach()
    if view["front"] < STOP_CM and not eyes.person:
        return "blocked"
    if not eyes.person:
        drive(1, 1)                      # short full-power start
        sleep(0.1)
    side, chosen_at = None, 0            # the side it is curving to, if any
    old, moved_at = view["front"], monotonic()
    straight_at = monotonic()
    while monotonic() < end:
        if monotonic() - straight_at > 4:   # wires can push the head, so straighten it
            view["front"] = look(0, 0.2)
            servo.detach()
            straight_at = monotonic()
        view["front"] = distance()
        if monotonic() - eyes.updated > 2:
            drive(0, 0)
            return "camera"
        if eyes.person and monotonic() > ignore_person_until:
            if not wait_for_person(end):
                return "person"
            side, old, moved_at = None, view["front"], monotonic()
            continue
        if view["front"] < STOP_CM:
            drive(0, 0)
            return "blocked"

        thing = eyes.thing
        if thing and eyes.side and side is None:   # the camera saw it first: pass it early
            side, chosen_at = eyes.side, monotonic()
            say(f"{thing} ahead. Going {side}.")
            log("AVOID", f"{thing}, going {side}")
        elif view["front"] > LOOK_CM + 20 and not thing and monotonic() - chosen_at > 0.4:
            side = None                  # clear again: go straight
        elif view["front"] < LOOK_CM and side is None:
            side, chosen_at = glance(), monotonic()
            if view["front"] < STOP_CM:
                drive(0, 0)
                return "blocked"

        if side:
            curve(side, 0.4 if thing else 0)   # keep the same side, so it does not zigzag
        else:
            drive(SPEED, SPEED)
        log("CURVE" if side else "DRIVE", side or "")

        if abs(view["front"] - old) > 6:
            old, moved_at = view["front"], monotonic()
        elif monotonic() - moved_at > (15 if view["front"] > 190 else 2):
            drive(0, 0)                  # over 190 cm it cannot tell, so wait longer
            return "stuck"
        sleep(0.1)
    return "time"


def first_look():
    """Before the first move: look left, front and right, then pause."""
    view["left"] = look(GLANCE, 0.5)
    view["front"] = look(0, 0.5)
    view["right"] = look(-GLANCE, 0.5)
    look(0, 0.3)                         # eyes front again
    log("READY")
    sleep(0.5)


def run():
    global ignore_person_until
    first_look()
    end = monotonic() + MAX_RUN
    last_scan, trouble, dead_ends = None, 0, 0
    while monotonic() < end:
        started = monotonic()
        why = cruise(end)
        if why == "time":
            break
        if why == "blocked" and monotonic() - started > 2:   # it really moved
            trouble = dead_ends = 0
        log("STOP", why)
        if why == "camera":
            log("HELP", f"the camera stopped: {eyes.error}")
            return
        if why == "person":              # still there: go around, if there is room
            space = full_scan()
            angle = 50 if space[50] >= space[-50] else -50
            if space[angle] >= OPEN_CM:
                say("Excuse me. I will go around.")
                turn(angle)
                ignore_person_until = monotonic() + 3
            continue
        if why == "stuck":
            back_up()

        space = full_scan()
        if last_scan and all(abs(space[a] - last_scan[a]) <= 8 for a in SCAN):
            trouble += 1                 # same view as before: the last turn did nothing
            log("NO-TURN", f"try {trouble}")
            if trouble > 4:
                log("HELP", "wheels are trapped, please move me")
                return
            back_up()
            space = full_scan()
        last_scan = space

        angle = best_angle(space)
        if angle is None:                # dead end: reverse, then turn right around
            dead_ends += 1
            if dead_ends > 4:
                log("HELP", "no way out, please move me")
                return
            log("DEAD END")
            back_up()
            back_up()
            space = full_scan()
            angle = best_angle(space)
            if angle is None or abs(angle) < 50:
                sides = {a: space[a] for a in SCAN if abs(a) >= 50}
                angle = 150 if max(sides, key=sides.get) > 0 else -150
            turn(angle)
            continue
        if why == "stuck":               # something beside the car caught it: turn away
            closest = min(SCAN, key=space.get)
            angle = -45 if closest > 0 or (closest == 0 and angle < 0) else 45
        if angle != 0:
            turn(angle)


def save_log():
    folder = Path(__file__).resolve().parent / "logs"
    folder.mkdir(exist_ok=True)
    path = folder / f"run_{datetime.now():%Y%m%d_%H%M%S}.csv"
    with open(path, "w", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(["seconds", "action", "left_cm", "front_cm", "right_cm",
                         "left_wheel", "right_wheel", "detail", "camera_sees"])
        writer.writerows(rows)
    names = [row[1] for row in rows]
    counts = ", ".join(f"{name} {names.count(name)}" for name in dict.fromkeys(names))
    print(f"\nSummary: {counts}\nLog saved: {path}")
    if len(looks) >= 4 and sum(looks) > len(looks) / 2:
        print(f"WARNING: left, front and right matched in {sum(looks)} of {len(looks)} looks. "
              "Check that the sensor head really turns.")


def quit_safely(*_):
    raise KeyboardInterrupt


# Stop the motors even if the terminal closes
signal.signal(signal.SIGTERM, quit_safely)
signal.signal(signal.SIGHUP, quit_safely)

try:
    print("Starting the camera. This takes a few seconds...")
    threading.Thread(target=eyes.watch, daemon=True).start()
    began = monotonic()
    while not eyes.updated:
        if eyes.error or monotonic() - began > 60:
            raise SystemExit(f"The camera did not start: {eyes.error or 'no picture after 60 s'}")
        sleep(0.1)
    web = ThreadingHTTPServer(("0.0.0.0", 8000), WebPage)
    web.daemon_threads = True
    threading.Thread(target=web.serve_forever, daemon=True).start()
    print("Live picture and STOP button: http://raspberrypi.local:8000")

    print("Waiting for the sensor... (stuck here? check TRIG and ECHO)")
    look(0, 0.5)
    began = monotonic()
    say("RyRu is ready.")
    run()
except KeyboardInterrupt:
    print("\nStopped.")
finally:
    signal.signal(signal.SIGTERM, signal.SIG_IGN)   # finish cleaning up first
    signal.signal(signal.SIGINT, signal.SIG_IGN)
    drive(0, 0)
    servo.detach()
    for part in (servo, sensor, left, right):
        part.close()
    if rows:
        save_log()