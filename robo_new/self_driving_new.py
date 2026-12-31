"""RyRu smooth driving: eyes front, look sideways only when something is ahead."""
import csv
import signal
import warnings
from datetime import datetime
from pathlib import Path
from time import monotonic, sleep

from gpiozero import AngularServo, DistanceSensor, Motor, PWMSoftwareFallback

warnings.simplefilter("ignore", PWMSoftwareFallback)   # pigpio does not run on a Pi 5

# ---- Settings you can change ----
SPEED = 0.9        # normal speed, 0 to 1
SLOW = 0.65        # speed near things. Raise it if the wheels hum
TURN_SPEED = 1.0   # speed for turning on the spot
LEFT_TRIM = 1.0    # car drifts right? lower this a little, e.g. 0.9
RIGHT_TRIM = 1.0   # car drifts left? lower this a little, e.g. 0.9
STOP_CM = 30       # stop when something in front is closer than this
LOOK_CM = 100      # look left and right when something in front is closer than this
OPEN_CM = 60       # a direction counts as open only with this much space
TURN_90 = 0.5      # seconds the car needs for a 90 degree turn on the spot
BACK_TIME = 0.6    # seconds for each reverse
MAX_RUN = 60       # the car stops by itself after this many seconds

LEFT_SIGN = 1      # change to -1 if the sensor looks the wrong way
OFFSET = 0         # small correction if the sensor is not quite straight
GLANCE = 40        # how far it looks to each side, in degrees
GLANCE_TIME = 0.3  # seconds for each look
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


def log(action, detail=""):
    """Print one line and keep it for the log file."""
    now = monotonic() - began
    rows.append([f"{now:.2f}", action, *(f"{view[k]:.0f}" for k in view),
                 f"{wheels[0]:.2f}", f"{wheels[1]:.2f}", detail])
    print(f"{now:6.2f}s {action:<8} L{view['left']:4.0f} F{view['front']:4.0f} "
          f"R{view['right']:4.0f} | wheels {wheels[0]:+.2f} {wheels[1]:+.2f} {detail}")

def first_look():
    """Before the first move: look left, front and right, then pause."""
    view["left"] = look(GLANCE, 0.5)
    view["front"] = look(0, 0.5)
    view["right"] = look(-GLANCE, 0.5)
    look(0, 0.3)                         # eyes front again
    log("READY")
    sleep(0.5)

def drive(left_speed, right_speed):
    wheels[:] = left_speed, right_speed
    left.value = left_speed * LEFT_TRIM
    right.value = right_speed * RIGHT_TRIM


def look(angle, wait):
    """Point the sensor (plus is left), wait, and return the distance in cm."""
    servo.angle = angle * LEFT_SIGN + OFFSET
    sleep(wait)
    return distance()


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
    side = "left" if view["left"] >= view["right"] else "right"
    log("LOOK", f"more space on the {side}")
    return side


def curve(side):
    """Bend toward one side. The closer the thing in front, the sharper the bend."""
    strength = min(1, max(0, (LOOK_CM - view["front"]) / (LOOK_CM - STOP_CM)))
    outer, inner = min(1, SLOW + 0.2), SLOW * (0.7 - 0.5 * strength)
    drive(*((inner, outer) if side == "left" else (outer, inner)))


def cruise(end):
    """Drive with eyes front. Return why it stopped: blocked, stuck or time."""
    view["front"] = look(0, 0.3)
    servo.detach()
    if view["front"] < STOP_CM:
        return "blocked"
    drive(1, 1)                          # short full-power start
    sleep(0.1)
    side, chosen_at = None, 0            # the side it is curving to, if any
    old, moved_at = view["front"], monotonic()
    while monotonic() < end:
        view["front"] = distance()
        if view["front"] < STOP_CM:
            drive(0, 0)
            return "blocked"

        if view["front"] > LOOK_CM + 20 and monotonic() - chosen_at > 0.4:
            side = None                  # clear again: go straight
        elif view["front"] < LOOK_CM and side is None:
            side, chosen_at = glance(), monotonic()
            if view["front"] < STOP_CM:
                drive(0, 0)
                return "blocked"

        if side:
            curve(side)                  # keep the same side, so it does not zigzag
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


def run():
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
                         "left_wheel", "right_wheel", "detail"])
        writer.writerows(rows)
    names = [row[1] for row in rows]
    counts = ", ".join(f"{name} {names.count(name)}" for name in dict.fromkeys(names))
    print(f"\nSummary: {counts}\nLog saved: {path}")


def quit_safely(*_):
    raise KeyboardInterrupt


# Stop the motors even if the terminal closes
signal.signal(signal.SIGTERM, quit_safely)
signal.signal(signal.SIGHUP, quit_safely)

try:
    print("Waiting for the sensor... (stuck here? check TRIG and ECHO)")
    look(0, 0.5)
    run()
except KeyboardInterrupt:
    print("\nStopped.")
finally:
    drive(0, 0)
    servo.detach()
    for part in (servo, sensor, left, right):
        part.close()
    save_log()