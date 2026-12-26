# ultrasonic_test/distance.py
from gpiozero import DistanceSensor
from time import sleep

sensor = DistanceSensor(echo=24, trigger=23, max_distance=2)  # max_distance in meters

while True:
    print(f"Distance: {sensor.distance * 100:.1f} cm")
    sleep(1)