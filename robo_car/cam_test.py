import cv2
import numpy as np
from time import sleep
from picamera2 import Picamera2
from libcamera import Transform

THRESH = 70
ROI_TOP = 0.5

cam = Picamera2()
cam.configure(cam.create_preview_configuration(
    main={"size": (640, 480), "format": "RGB888"},
    transform=Transform(hflip=True, vflip=True)))
cam.start()
sleep(1)
frame = cam.capture_array()
cam.stop()

h, w = frame.shape[:2]
top = int(h * ROI_TOP)
gray = cv2.cvtColor(frame[top:, :], cv2.COLOR_BGR2GRAY)
gray = cv2.GaussianBlur(gray, (7, 7), 0)
_, mask = cv2.threshold(gray, THRESH, 255, cv2.THRESH_BINARY_INV)

print("brightness percentiles 5/25/50/75/95:",
      [int(v) for v in np.percentile(gray, [5, 25, 50, 75, 95])])

contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
for c in sorted(contours, key=cv2.contourArea, reverse=True)[:3]:
    x, y, bw, bh = cv2.boundingRect(c)
    print(f"blob area={int(cv2.contourArea(c))}  x={x} y={y} width={bw} height={bh}")

cv2.imwrite("diag_frame.jpg", frame)
cv2.imwrite("diag_mask.jpg", mask)