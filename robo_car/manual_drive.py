import curses
import time
from gpiozero import Motor, DistanceSensor, AngularServo
from time import sleep

SPEED = 0.7
TURN_SPEED = 0.6
LEFT_TRIM = 1.0       # use your tuned values
RIGHT_TRIM = 1.0
STOP_CM = 25          # block forward motion closer than this

FIRST_PRESS_WINDOW = 0.55   # covers the keyboard's initial repeat delay
REPEAT_WINDOW = 0.12        # once repeat is flowing, stop quickly after release

left = Motor(forward=5, backward=6)
right = Motor(forward=13, backward=19)
sensor = DistanceSensor(echo=24, trigger=23, max_distance=2)

servo = AngularServo(18, min_angle=0, max_angle=180,
                     min_pulse_width=0.0005, max_pulse_width=0.0025)
servo.angle = 90
sleep(0.5)
servo.detach()

KEYMAP = {
    curses.KEY_UP: "forward",
    curses.KEY_DOWN: "backward",
    curses.KEY_LEFT: "left",
    curses.KEY_RIGHT: "right",
}

def set_motor(motor, value, trim):
    if value > 0:
        motor.forward(min(value * trim, 1.0))
    elif value < 0:
        motor.backward(min(-value * trim, 1.0))
    else:
        motor.stop()

def drive(l, r):
    set_motor(left, l, LEFT_TRIM)
    set_motor(right, r, RIGHT_TRIM)

def main(stdscr):
    stdscr.nodelay(True)
    stdscr.keypad(True)
    direction = None
    last_time = 0.0
    repeating = False

    while True:
        # drain all queued keys, keep the latest
        key = None
        while True:
            k = stdscr.getch()
            if k == -1:
                break
            key = k

        now = time.monotonic()

        if key in (ord('q'), ord('Q')):
            break
        elif key == ord(' '):
            direction = None
            repeating = False
        elif key in KEYMAP:
            new_dir = KEYMAP[key]
            repeating = (new_dir == direction and (now - last_time) < 0.25)
            direction = new_dir
            last_time = now

        window = REPEAT_WINDOW if repeating else FIRST_PRESS_WINDOW
        if direction and (now - last_time) > window:
            direction = None
            repeating = False

        distance_cm = sensor.distance * 100
        if direction == "forward" and distance_cm < STOP_CM:
            direction = None
            repeating = False

        if direction == "forward":
            drive(SPEED, SPEED)
        elif direction == "backward":
            drive(-SPEED, -SPEED)
        elif direction == "left":
            drive(-TURN_SPEED, TURN_SPEED)
        elif direction == "right":
            drive(TURN_SPEED, -TURN_SPEED)
        else:
            drive(0, 0)

        stdscr.erase()
        stdscr.addstr(0, 0, "Hold arrows to move   Space: stop   Q: quit")
        stdscr.addstr(2, 0, f"Moving: {str(direction):10s}  Distance: {distance_cm:6.1f} cm")
        stdscr.refresh()
        curses.napms(30)

try:
    curses.wrapper(main)
finally:
    drive(0, 0)
    print("stopped")