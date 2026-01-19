# buddy_simulator.py
import requests
import time
import argparse
import random

parser = argparse.ArgumentParser()
parser.add_argument("--api", type=str, default="http://127.0.0.1:8000/buddy-checkin")
parser.add_argument("--soldier", type=str, default="W101")
parser.add_argument("--interval", type=int, default=10, help="seconds between check-ins")
parser.add_argument("--miss-prob", type=float, default=0.05, help="probability to simulate missed check-in")
args = parser.parse_args()

API_URL = args.api
SOLDIER_ID = args.soldier
INTERVAL = args.interval

print(f"Starting buddy simulator for {SOLDIER_ID} every {INTERVAL}s")
while True:
    status = "ok"
    if random.random() < args.miss_prob:
        status = "missed"
    payload = {"soldier_id": SOLDIER_ID, "status": status}
    try:
        r = requests.post(API_URL, json=payload, timeout=2)
        print(f"Posted check-in: {status} -> {r.status_code}")
    except Exception as e:
        print("Failed to post check-in:", e)
    time.sleep(INTERVAL)
