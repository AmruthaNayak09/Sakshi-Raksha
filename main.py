# main.py
from fastapi import FastAPI, HTTPException
from fastapi import FastAPI, HTTPException, UploadFile, File
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from datetime import datetime
from sqlalchemy import create_engine, Column, Integer, String, DateTime
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker
import cv2, time, requests, json, threading, os, platform
from passlib.context import CryptContext
import torch
import torchvision.transforms as transforms
from collections import deque
from PIL import Image
import torch.nn as nn
import torchvision.models.video as video_models

# ================== CONFIG ==================
MODEL_PATH = "fight_model.pth"
DATABASE_URL = "sqlite:///./sakhi.db"
ALERT_API = "http://127.0.0.1:8000/alert"
SOLDIER_ID = "W101"
MOTION_THRESHOLD = 400000
COOLDOWN = 5
STATIC_DIR = os.path.join(os.path.dirname(__file__), "static")
# ============================================

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
app = FastAPI(title="SakhiRaksha Backend")

# Allow local CORS for the Streamlit -> FastAPI interactions and browser fetches
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # ok for local dev, restrict for production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# --- DB setup ---
engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
Base = declarative_base()

# --- DB Models ---
class AlertDB(Base):
    __tablename__ = "alerts"
    id = Column(Integer, primary_key=True, index=True)
    soldier_id = Column(String, index=True)
    type = Column(String)   # "aggression", "sos", "missed-checkin"
    extra_info = Column(String, nullable=True)
    timestamp = Column(DateTime, default=datetime.utcnow)

class BuddyDB(Base):
    __tablename__ = "buddy_status"
    id = Column(Integer, primary_key=True, index=True)
    soldier_id = Column(String, index=True)
    status = Column(String)  # "ok", "missed"
    timestamp = Column(DateTime, default=datetime.utcnow)

class UserDB(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True, index=True)
    soldier_id = Column(String, unique=True, index=True)
    name = Column(String)
    post = Column(Integer)   # 1 = Commander, 2 = Soldier
    password_hash = Column(String)

Base.metadata.create_all(bind=engine)

# --- Pydantic Models ---
class Alert(BaseModel):
    soldier_id: str
    type: str
    extra_info: str = None

class Checkin(BaseModel):
    soldier_id: str
    status: str

class User(BaseModel):
    soldier_id: str
    name: str
    post: int
    password: str

class Login(BaseModel):
    soldier_id: str
    password: str

# --- Endpoints ---
@app.post("/alert")
def create_alert(alert: Alert):
    if alert.type not in ("aggression", "sos", "missed-checkin"):
        raise HTTPException(status_code=400, detail="Invalid alert type")
    db = SessionLocal()
    db_alert = AlertDB(soldier_id=alert.soldier_id, type=alert.type, extra_info=alert.extra_info)
    db.add(db_alert)
    db.commit()
    db.refresh(db_alert)
    return {"msg": "Alert stored", "id": db_alert.id, "type": db_alert.type,
            "extra_info": db_alert.extra_info, "time": db_alert.timestamp.isoformat()}

@app.post("/buddy-checkin")
def buddy_checkin(checkin: Checkin):
    if checkin.status not in ("ok", "missed"):
        raise HTTPException(status_code=400, detail="Invalid status")
    db = SessionLocal()
    db_check = BuddyDB(soldier_id=checkin.soldier_id, status=checkin.status)
    db.add(db_check)
    db.commit()
    db.refresh(db_check)
    return {"msg": "Check-in stored", "id": db_check.id, "status": db_check.status,
            "time": db_check.timestamp.isoformat()}

@app.get("/dashboard")
def get_dashboard():
    db = SessionLocal()
    alerts = db.query(AlertDB).order_by(AlertDB.timestamp.desc()).limit(25).all()
    buddies = db.query(BuddyDB).order_by(BuddyDB.timestamp.desc()).limit(200).all()
    return {
        "alerts": [{"id": a.id, "soldier_id": a.soldier_id, "type": a.type,
                    "extra_info": a.extra_info, "time": a.timestamp.isoformat()} for a in alerts],
        "buddy_status": [{"id": b.id, "soldier_id": b.soldier_id, "status": b.status,
                          "time": b.timestamp.isoformat()} for b in buddies]
    }

@app.post("/register")
def register_user(user: User):
    db = SessionLocal()
    existing = db.query(UserDB).filter(UserDB.soldier_id == user.soldier_id).first()
    if existing:
        raise HTTPException(status_code=400, detail="User already exists")
    db_user = UserDB(soldier_id=user.soldier_id, name=user.name,
                     post=user.post, password_hash=pwd_context.hash(user.password))
    db.add(db_user)
    db.commit()
    db.refresh(db_user)
    return {"msg": "User registered", "soldier_id": db_user.soldier_id, "post": db_user.post}

@app.post("/login")
def login_user(payload: Login):
    db = SessionLocal()
    user = db.query(UserDB).filter(UserDB.soldier_id == payload.soldier_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    if not pwd_context.verify(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid password")
    # Return minimal data; client (login.html) will handle redirect
    return {"msg": "Login success", "soldier_id": user.soldier_id,
            "name": user.name, "post": user.post}

@app.post("/logout")
def logout():
    return {"msg": "Logged out"}

@app.get("/whoami")
def whoami():
    # ⚠️ For demo: return a fake commander by default
    return {"soldier_id": "W101", "name": "Demo Commander", "post": 1}


# --- Alarm ---
def play_alarm():
    try:
        if platform.system() == "Windows":
            import winsound
            winsound.Beep(1000, 700)
            winsound.Beep(800, 700)
            winsound.Beep(1200, 700)
        else:
            os.system('play -nq -t alsa synth 0.7 sine 1000')
    except Exception as e:
        print("⚠ Could not play alarm:", e)

# --- AI Model Setup (non-blocking attempts; safe fallback to motion-only) ---
device = "cuda" if torch.cuda.is_available() else "cpu"
try:
    fight_model = video_models.mc3_18(weights=None)
    fight_model.fc = nn.Linear(fight_model.fc.in_features, 2)
    state_dict = torch.load(MODEL_PATH, map_location=device)
    if isinstance(state_dict, dict) and "state_dict" in state_dict:
        state_dict = state_dict["state_dict"]
    fight_model.load_state_dict(state_dict)
    fight_model = fight_model.to(device)
    fight_model.eval()
    print("✅ Fight detection model loaded")
except Exception as e:
    fight_model = None
    print("⚠ Fight detection model not found / incompatible. Falling back to motion-only. Error:", e)

transform = transforms.Compose([
    transforms.Resize((224, 224)),
    transforms.ToTensor()
])
frame_buffer = deque(maxlen=16)

camera = None
last_alert_time = 0

# --- Video generator ---
def generate_frames():
    global camera, last_alert_time

    # Lazy initialization of camera
    if camera is None:
        camera = cv2.VideoCapture(0)

    ret, frame1 = camera.read()
    ret, frame2 = camera.read()

    while True:
        if not ret:
            break

        # === MOTION DETECTION ONLY for live ===
        diff = cv2.absdiff(frame1, frame2)
        gray = cv2.cvtColor(diff, cv2.COLOR_BGR2GRAY)
        blur = cv2.GaussianBlur(gray, (7, 7), 0)
        _, thresh = cv2.threshold(blur, 30, 255, cv2.THRESH_BINARY)
        dilated = cv2.dilate(thresh, None, iterations=3)
        motion_score = cv2.countNonZero(dilated)

        if motion_score > MOTION_THRESHOLD and (time.time() - last_alert_time > COOLDOWN):
            last_alert_time = time.time()
            payload = {
                "soldier_id": SOLDIER_ID,
                "type": "aggression",
                "extra_info": json.dumps({"motion_score": motion_score})
            }
            try:
                requests.post(ALERT_API, json=payload, timeout=2)
                print("[Motion ALERT SENT]")
            except Exception as e:
                print("❌ Motion alert failed:", e)

            threading.Thread(target=play_alarm, daemon=True).start()
            cv2.putText(
                frame1,
                "⚠ AGGRESSION DETECTED ⚠",
                (50, 140),
                cv2.FONT_HERSHEY_SIMPLEX,
                1.0,
                (0, 255, 255),
                2
            )

        # Encode frame
        _, buffer = cv2.imencode('.jpg', frame1)
        frame_bytes = buffer.tobytes()
        yield (
            b'--frame\r\n'
            b'Content-Type: image/jpeg\r\n\r\n' +
            frame_bytes +
            b'\r\n'
        )

        frame1 = frame2
        ret, frame2 = camera.read()

@app.get("/video_feed")
def video_feed():
    return StreamingResponse(generate_frames(),
        media_type="multipart/x-mixed-replace; boundary=frame")

# --- New Endpoint: AI analysis for uploaded videos ---
@app.post("/analyze_video")
def analyze_video(file: UploadFile = File(...)):
    try:
        # Save temp video file
        temp_path = f"temp_{int(time.time())}.mp4"
        with open(temp_path, "wb") as f:
            f.write(file.file.read())

        cap = cv2.VideoCapture(temp_path)
        fps = cap.get(cv2.CAP_PROP_FPS)
        frame_count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        duration = frame_count / fps if fps > 0 else 0

        results = []
        buffer = deque(maxlen=16)

        while True:
            ret, frame = cap.read()
            if not ret:
                break

            img_pil = Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
            tensor = transform(img_pil).unsqueeze(0)  # [1,3,224,224]
            buffer.append(tensor)

            if fight_model and len(buffer) == 16:
                try:
                    # [16,3,224,224] → [3,16,224,224] → [1,3,16,224,224]
                    clip = torch.stack([t.squeeze(0) for t in buffer], dim=1)
                    inputs = clip.unsqueeze(0).to(device)
                    with torch.no_grad():
                        pred = fight_model(inputs)
                        prob = torch.softmax(pred, dim=1)[0][1].item()
                        if prob > 0.7:  # threshold
                            timestamp = cap.get(cv2.CAP_PROP_POS_MSEC) / 1000.0
                            results.append({"time_sec": round(timestamp, 2), "confidence": round(prob, 3)})
                except Exception as e:
                    print("AI processing error on upload:", e)

        cap.release()
        os.remove(temp_path)
        return {"duration_sec": duration, "detections": results}

    except Exception as e:
        return {"error": str(e)}

# Serve static (login.html etc.)
if not os.path.isdir(STATIC_DIR):
    os.makedirs(STATIC_DIR, exist_ok=True)
app.mount("/", StaticFiles(directory=STATIC_DIR, html=True), name="static")
