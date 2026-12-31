"""Check every part one at a time: LED, servo, distance sensor, both motors."""
from time import sleep

from gpiozero import LED, AngularServo, DistanceSensor, Motor

SPEED = 1.0
results = {}


def ask(name, question):
    answer = input(f"   {question} (y/n): ").strip().lower()
    results[name] = answer.startswith("y")


def check_led():
    print("\n1. LED: blinks 3 times")
    with LED(17) as led:
        for _ in range(3):
            led.on()
            sleep(0.5)
            led.off()
            sleep(0.5)
    ask("LED", "Did it blink?")


def check_servo():
    print("\n2. SERVO: centre, one side, other side, centre")
    with AngularServo(18, min_angle=-90, max_angle=90,
                      min_pulse_width=0.0006, max_pulse_width=0.0024) as servo:
        for angle in (0, -60, 60, 0):
            servo.angle = angle
            sleep(0.7)
        servo.detach()
    ask("Servo", "Did it turn both ways?")


def check_sensor():
    print("\n3. SENSOR: move your hand closer and farther for 5 seconds")
    with DistanceSensor(echo=24, trigger=23, max_distance=2, queue_len=5) as sensor:
        for _ in range(10):
            print(f"   {sensor.distance * 100:.0f} cm")
            sleep(0.5)
    ask("Sensor", "Did the number follow your hand?")


def check_motor(name, forward, backward):
    print(f"\n{name} wheel: forward, then backward")
    with Motor(forward=forward, backward=backward) as motor:
        motor.forward(SPEED)
        sleep(1.5)
        motor.stop()
        sleep(0.7)
        motor.backward(SPEED)
        sleep(1.5)
        motor.stop()
    ask(f"{name} wheel", f"Did ONLY the {name} wheel turn, forward first?")


try:
    check_led()
    check_servo()
    check_sensor()
    input("\n4. MOTORS: lift the car, put the batteries in, then press Enter")
    check_motor("LEFT", 5, 6)
    check_motor("RIGHT", 13, 19)
except KeyboardInterrupt:
    print("\nStopped early.")

print("\n--- Results ---")
for part, ok in results.items():
    print(f"{part:<12} {'OK' if ok else 'CHECK WIRING'}")