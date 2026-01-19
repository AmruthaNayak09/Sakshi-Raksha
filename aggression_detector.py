# aggression_detector.py
import cv2
import requests
import time
import argparse
import json

parser = argparse.ArgumentParser()
parser.add_argument("--api", type=str, default="http://127.0.0.1:8000/alert")
parser.add_argument("--soldier", type=str, default="W101")
parser.add_argument("--threshold", type=int, default=400000, help="motion pixel threshold")
parser.add_argument("--cooldown", type=int, default=5, help="seconds between alerts")
args = parser.parse_args()

API_URL = args.api
SOLDIER_ID = args.soldier
MOTION_THRESHOLD = args.threshold
COOLDOWN = args.cooldown

cap = cv2.VideoCapture(0)
if not cap.isOpened():
    print("ERROR: Could not open webcam (index 0).")
    exit(1)

ret, frame1 = cap.read()
ret, frame2 = cap.read()
last_alert_time = 0

print("Starting aggression detector. Move quickly in front of camera to trigger an alert.")
while True:
    if frame1 is None or frame2 is None:
        break

    diff = cv2.absdiff(frame1, frame2)
    gray = cv2.cvtColor(diff, cv2.COLOR_BGR2GRAY)
    blur = cv2.GaussianBlur(gray, (7,7), 0)
    _, thresh = cv2.threshold(blur, 30, 255, cv2.THRESH_BINARY)
    dilated = cv2.dilate(thresh, None, iterations=3)
    motion_score = cv2.countNonZero(dilated)

    cv2.putText(frame1, f"MotionScore: {motion_score}", (10,30),
                cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0,255,0), 2)
    cv2.imshow("SakhiCam (press ESC to quit)", frame1)

    if motion_score > MOTION_THRESHOLD and (time.time() - last_alert_time > COOLDOWN):
        print("[ALERT] Aggression-like motion detected:", motion_score)
        payload = {
            "soldier_id": SOLDIER_ID,
            "type": "aggression",
            "extra_info": json.dumps({"motion_score": motion_score})
        }
        try:
            r = requests.post(API_URL, json=payload, timeout=2)
            print("Backend response:", r.status_code, r.text)
        except Exception as e:
            print("Failed to send alert:", e)
        last_alert_time = time.time()

    frame1 = frame2
    ret, frame2 = cap.read()
    if not ret:
        break

    key = cv2.waitKey(10) & 0xFF
    if key == 27:  # ESC
        break

cap.release()
cv2.destroyAllWindows()
