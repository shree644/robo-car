# blink_test/loop_skeleton.py
import os
os.environ["GPIOZERO_PIN_FACTORY"] = "mock"

from gpiozero import LED
from time import sleep

class SimpleRobot:
    def __init__(self):
        self.led = LED(17)
        self.tick_count = 0

    def sense(self):
        # later: read real sensor (ultrasonic, camera, etc.)
        self.tick_count += 1
        return {"tick": self.tick_count}

    def think(self, observation):
        # later: real decision logic (PID, policy, rules)
        return "on" if observation["tick"] % 2 == 0 else "off"

    def act(self, decision):
        if decision == "on":
            self.led.on()
        else:
            self.led.off()
        print(f"tick={self.tick_count} -> {decision}")

    def run(self, iterations=10):
        for _ in range(iterations):
            obs = self.sense()
            decision = self.think(obs)
            self.act(decision)
            sleep(0.5)

if __name__ == "__main__":
    SimpleRobot().run()