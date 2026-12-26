# blink_test/blink.py
import os
# os.environ["GPIOZERO_PIN_FACTORY"] = "mock"   # <-- fake hardware, remove this line once real LED is wired

from gpiozero import LED
from time import sleep

led = LED(17)   # pin number is meaningless right now, that's fine
user_choice = int(input("entrer 1 to turn on and 0 to turn off "))
while(True):
    if user_choice == 1:
        led.on()
        print("LED ON")
    elif user_choice == 0:
        led.off()
        print("LED OFF")
    else:
        print("Invalid choice")
        exit()
    sleep(2)
    user_choice = int(input("entrer 1 to turn on and 0 to turn off "))
# for _ in range(10):
#     led.on()
#     print("LED ON")
#     sleep(0.5)
#     # led.off()
#     print("LED OFF")
#     sleep(0.5)