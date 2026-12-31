"""Test each motor alone, then drive. Left = GPIO5/6, right = GPIO13/19."""
from time import sleep

from gpiozero import Motor

SPEED = 1.0   # 0 to 1. Raise it if the motors hum but do not turn
RUN = 1.5     # seconds for each move
PAUSE = 1.0   # rest between moves

left = Motor(forward=5, backward=6)
right = Motor(forward=13, backward=19)


def stop():
    left.stop()
    right.stop()


def step(name, left_speed, right_speed):
    print(name)
    left.value = left_speed
    right.value = right_speed
    sleep(RUN)
    stop()
    sleep(PAUSE)


try:
    step("1. LEFT wheel forward", SPEED, 0)
    step("2. RIGHT wheel forward", 0, SPEED)
    step("3. Both forward", SPEED, SPEED)
    step("4. Both backward", -SPEED, -SPEED)
    step("5. Turn left", -SPEED, SPEED)
    step("6. Turn right", SPEED, -SPEED)
    print("Done.")
except KeyboardInterrupt:
    print("\nStopped.")
finally:
    stop()
    left.close()
    right.close()