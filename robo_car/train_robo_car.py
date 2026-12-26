import cv2
from picamera2 import Picamera2
from libcamera import Transform
from time import sleep

DARK_LINE = True    # True = dark tape on a light floor, False = light tape on a dark floor
THRESH = 70         # 0-255 brightness cutoff, tune this
ROI_TOP = 0.5       # only look at the bottom half (closest to the car)
MIN_PIXELS = 500    # ignore specks smaller than this

cam = Picamera2()
cam.configure(cam.create_preview_configuration(
    main={"size": (640, 480), "format": "RGB888"},
    transform=Transform(hflip=True, vflip=True)))
cam.start()
sleep(1)

def find_line(frame):
    h, w = frame.shape[:2]
    top = int(h * ROI_TOP)
    gray = cv2.cvtColor(frame[top:, :], cv2.COLOR_BGR2GRAY)
    gray = cv2.GaussianBlur(gray, (7, 7), 0)
    mode = cv2.THRESH_BINARY_INV if DARK_LINE else cv2.THRESH_BINARY
    _, mask = cv2.threshold(gray, THRESH, 255, mode)
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, (5, 5))
    m = cv2.moments(mask)
    if m["m00"] < MIN_PIXELS * 255:
        return None, mask, top
    cx = int(m["m10"] / m["m00"])
    cy = int(m["m01"] / m["m00"]) + top
    offset = (cx - w / 2) / (w / 2)
    return (offset, cx, cy), mask, top

try:
    while True:
        frame = cam.capture_array()
        result, mask, top = find_line(frame)
        h, w = frame.shape[:2]
        cv2.line(frame, (0, top), (w, top), (255, 0, 0), 2)
        cv2.line(frame, (w // 2, top), (w // 2, h), (0, 255, 0), 2)
        if result:
            offset, cx, cy = result
            cv2.circle(frame, (cx, cy), 10, (0, 0, 255), -1)
            print(f"offset: {offset:+.2f}")
        else:
            print("no line")
        cv2.imwrite("debug_frame.jpg", frame)
        cv2.imwrite("debug_mask.jpg", mask)
        sleep(0.2)
except KeyboardInterrupt:
    cam.stop()