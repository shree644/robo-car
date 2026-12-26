from gpiozero import Motor, DistanceSensor, AngularServo, LED
from time import sleep

class ObstacleStopRobot:
    STOP_CM = 25      # stop when closer than this
    RESUME_CM = 35    # drive again once clear beyond this
    SPEED = 0.7       # 0.0 to 1.0, lower = more stopping margin

    def __init__(self):
        self.left = Motor(forward=5, backward=6)
        self.right = Motor(forward=13, backward=19)
        self.sensor = DistanceSensor(echo=24, trigger=23, max_distance=2)
        self.servo = AngularServo(18, min_angle=0, max_angle=180,
                                  min_pulse_width=0.0005, max_pulse_width=0.0025)
        self.led = LED(17)
        self.servo.angle = 90      # point sensor straight ahead
        sleep(0.5)
        self.servo.detach()        # stop servo jitter
        self.driving = False

    def sense(self):
        return self.sensor.distance * 100

    def think(self, distance_cm):
        if self.driving:
            return distance_cm >= self.STOP_CM       # keep driving if clear
        return distance_cm > self.RESUME_CM          # only restart when well clear

    def act(self, go):
        if go and not self.driving:
            self.left.forward(self.SPEED)
            self.right.forward(self.SPEED)
            self.driving = True
            self.led.on()
        elif not go and self.driving:
            self.left.stop()
            self.right.stop()
            self.driving = False
            self.led.off()

    def run(self):
        try:
            while True:
                distance_cm = self.sense()
                self.act(self.think(distance_cm))
                state = "DRIVING" if self.driving else "STOPPED"
                print(f"{distance_cm:6.1f} cm  [{state}]")
                sleep(0.05)
        except KeyboardInterrupt:
            pass
        finally:
            self.left.stop()
            self.right.stop()
            print("stopped")

if __name__ == "__main__":
    ObstacleStopRobot().run()