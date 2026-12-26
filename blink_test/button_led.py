import os
from signal import pause
# os.environ["GPIOZERO_PIN_FACTORY"] = "mock"   # <-- fake hardware, remove this line once real LED is wired

from gpiozero import LED, Button
from time import sleep

led_red = LED(17) 
led_green = LED(27)  # pin number is meaningless right now, that's fine
led_blue = LED(22)  # pin number is meaningless right now, that's fine
button = Button(26)   # pin number is meaningless right now, that's fine


global i
i = 0

# button.when_released = led.off
# while True:
#     if i == 0:
#         if button.is_pressed:
#             led_red.on()
#             led_green.off()
#             led_blue.off()
#             i=1
#             sleep(1)
#     elif i == 1:
#        if button.is_pressed:
#                    led_red.off()
#                    led_blue.off()
#                    led_green.on()
#                    i=2
#                    sleep(1)

#     elif i == 2:
#         if button.is_pressed:
#             i = 0
#             led_red.off()
#             led_green.off()
#             led_blue.on()
#             sleep(1)
#     elif i == 0:
#         if button.is_pressed:
#             led_blue.off()
#             led_red.off()
#             led_green.off()
#             exit(0)

def switch_led():
    global i
    if i%3 == 0:
        led_red.on()
        led_green.off()
        led_blue.off()
        i += 1
    elif i%3 == 1:
        led_red.off()
        led_green.on()
        led_blue.off()
        i += 1
    elif i%3 == 2:
        led_red.off()
        led_green.off()
        led_blue.on()
        i += 1

button.when_pressed = switch_led
pause()



# while True:
#     # button = Button(26) 
#     if button.is_pressed:
#         print("button is pressed")
#         led.on()
#         sleep(2)
#     else:
#         print("button is not pressed")
#         led.off()
    
#     print("button ON")
# else:
#     led.off()
#     print("LED OFF")
# sleep(2)