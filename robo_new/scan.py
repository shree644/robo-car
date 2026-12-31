"""Turn the sensor with the servo, and report which side has the most space."""
from time import sleep

from gpiozero import AngularServo, DistanceSensor

ANGLES = {"right": -60, "front": 0, "left": 60}   # swap -60 and 60 if sides are reversed
WAIT = 1.0   # seconds to turn, then collect fresh readings

servo = AngularServo(18, min_angle=-90, max_angle=90,
                     min_pulse_width=0.0006, max_pulse_width=0.0024)
sensor = DistanceSensor(echo=24, trigger=23, max_distance=2, queue_len=5)

print("Scanning. Press Ctrl+C to stop.")
try:
    while True:
        space = {}
        for name, angle in ANGLES.items():
            servo.angle = angle
            sleep(WAIT)
            space[name] = sensor.distance * 100
            print(f"{name:>5}: {space[name]:.0f} cm")
        print("Most space:", max(space, key=space.get), "\n")
except KeyboardInterrupt:
    print("\nStopped.")
finally:
    servo.angle = 0
    sleep(0.5)
    servo.detach()
    servo.close()
    sensor.close()