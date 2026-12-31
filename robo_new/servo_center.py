"""Hold the servo at its middle position (0) while you mount the sensor."""
from gpiozero import AngularServo

servo = AngularServo(18, initial_angle=0, min_angle=-90, max_angle=90,
                     min_pulse_width=0.0006, max_pulse_width=0.0024)
try:
    input("Servo is at 0. Mount the sensor facing front, then press Enter.")
finally:
    servo.detach()
    servo.close()