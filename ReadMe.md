# Robo car: learning physical AI

A Raspberry Pi 5 robot car I'm building while learning robotics and physical AI.
It sees (YOLO), listens (Vosk voice commands) and talks (espeak-ng).

## Hardware
Raspberry Pi 5, 2WD chassis, L293D motor driver, Pi Camera Module 3,
HC-SR04 ultrasonic sensor, SG90 servo, Bluetooth speaker, power bank.

![robo car 3D design](image.png)

## Pins (BCM)
| Part | GPIO |
|---|---|
| Servo | 18 |
| Ultrasonic trigger / echo | 23 / 24 |
| LED / Buzzer | 17 / 27 |
| LCD (I2C) | 2 / 3 |
| Left motor (IN1/IN2) | 5 / 6 |
| Right motor (IN3/IN4) | 13 / 19 |

## Run
cd ~/robotics && ~/yolo-env/bin/python3 robo_car/detect_live.py

## Models (not in the repo)
Download the Vosk model `vosk-model-small-en-us-0.15` into `robo_car/`.