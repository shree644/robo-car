from gpiozero import Motor
from time import sleep

left_motor = Motor(forward=5, backward=6)
right_motor = Motor(forward=13, backward=19)

# Forward
while(True):
    left_motor.forward()
    right_motor.forward()
    sleep(2)

# Stop
left_motor.stop()
right_motor.stop()
sleep(1)

# Backward
left_motor.backward()
right_motor.backward()
sleep(2)

left_motor.stop()
right_motor.stop()
# from gpiozero import Motor
# from time import sleep

# left = Motor(forward=5, backward=6)
# right = Motor(forward=13, backward=19)

# steps = [
#     ("LEFT  forward",  left.forward),
#     ("LEFT  backward", left.backward),
#     ("RIGHT forward",  right.forward),
#     ("RIGHT backward", right.backward),
# ]

# try:
#     while True:
#         for name, action in steps:
#             print(f">> {name}")
#             action()
#             print(f"   GPIO out: L=({left.forward_device.value},{left.backward_device.value})"
#                   f" R=({right.forward_device.value},{right.backward_device.value})")
#             sleep(2)
#             left.stop()
#             right.stop()
#             sleep(1)
# except KeyboardInterrupt:
#     left.stop()
#     right.stop()
#     print("stopped")