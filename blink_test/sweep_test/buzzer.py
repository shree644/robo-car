from gpiozero import AngularServo, DistanceSensor, LED, Buzzer
from time import sleep

class ScannerRobot:
    def __init__(self):
        self.servo = AngularServo(18, min_angle=0, max_angle=180,
                                   min_pulse_width=0.0005, max_pulse_width=0.0025)
        self.sensor = DistanceSensor(echo=24, trigger=23, max_distance=2)
        self.led = LED(17)
        self.buzzer = Buzzer(27)
        self.threshold_cm = 15

    def sense(self):
        return self.sensor.distance * 100  # distance in cm

    def think(self, distance_cm):
        return distance_cm < self.threshold_cm  # True = alert

    def act(self, angle, alert):
        self.servo.angle = angle
        while alert:
            self.led.on()
            self.buzzer.on()
            sleep(0.3)
            self.led.off()
            self.buzzer.off()
            sleep(0.3)
            distance_cm = self.sensor.distance * 100
            alert = self.think(distance_cm)
        else:
            self.led.off()
            self.buzzer.off()

    def run(self):
        while True:
            for angle in list(range(0, 181, 10)) + list(range(180, -1, -10)):
                self.servo.angle = angle
                sleep(0.3)
                distance_cm = self.sense()
                alert = self.think(distance_cm)
                self.act(angle, alert)
                status = "ALERT" if alert else "clear"
                print(f"Angle: {angle:3d}°  Distance: {distance_cm:6.1f}cm  [{status}]")

if __name__ == "__main__":
    robot = ScannerRobot()
    robot.run()