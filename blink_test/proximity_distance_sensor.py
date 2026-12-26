# ultrasonic_test/proximity_alert.py
from gpiozero import DistanceSensor, LED
from time import sleep

sensor = DistanceSensor(echo=24, trigger=23, max_distance=2)
led = LED(17)

THRESHOLD_CM = 150   # adjust based on how sensitive you want it

while True:
    distance_cm = sensor.distance * 100

    if distance_cm < THRESHOLD_CM:
        led.on()
        print(f"Object detected! {distance_cm:.1f}cm — LED ON")
    else:
        led.off()
        print(f"{distance_cm:.1f}cm — clear")

    sleep(0.2)