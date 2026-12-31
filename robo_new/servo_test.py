"""Move the servo: centre, one side, other side, centre. Signal on GPIO18 (pin 12)."""
from time import sleep

from gpiozero import AngularServo

servo = AngularServo(18, min_angle=-90, max_angle=90,
                     min_pulse_width=0.0006, max_pulse_width=0.0024)
try:
    while True:
        for angle in [0, -90, 0, 90, 0]:
            print("Angle:", angle)
            servo.angle = angle
            sleep(0.7)
finally:
    servo.detach()   # stop the signal so the servo does not buzz
    servo.close()