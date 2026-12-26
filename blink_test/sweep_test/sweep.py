# scanner/scan.py
from gpiozero import AngularServo, DistanceSensor
from time import sleep

servo = AngularServo(18, min_angle=0, max_angle=180,
                      min_pulse_width=0.0005, max_pulse_width=0.0025)
sensor = DistanceSensor(echo=24, trigger=23, max_distance=2)

while True:
    for angle in range(0, 181, 10):
        servo.angle = angle
        sleep(0.3)   # let the servo physically settle before measuring
        distance_cm = sensor.distance * 100
        print(f"Angle: {angle:3d}°  Distance: {distance_cm:6.1f}cm")

    for angle in range(180, -1, -10):
        servo.angle = angle
        sleep(0.3)
        distance_cm = sensor.distance * 100
        print(f"Angle: {angle:3d}°  Distance: {distance_cm:6.1f}cm")