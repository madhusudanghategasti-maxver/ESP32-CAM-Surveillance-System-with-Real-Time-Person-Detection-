import os
import threading
from datetime import datetime
import cv2
import numpy as np
import requests
from ultralytics import YOLO

# ─────────────────────────────────────────
# CONFIGURATION
# ─────────────────────────────────────────
ESP32_IP = "http://172.20.10.14"
# ESP32-CAM default stream is usually :81/stream
STREAM_URL = f"{ESP32_IP}:81/stream"
ALERT_URL = f"{ESP32_IP}:81/beep"

SNAPSHOT_FOLDER = "snapshots"
os.makedirs(SNAPSHOT_FOLDER, exist_ok=True)

PERSON_CLASS_ID = 0
CONFIDENCE_THRESHOLD = 0.5
COOLDOWN_FRAMES = 30

print("[INFO] Loading YOLOv8 model...")
model = YOLO("yolov8n.pt")
print("[INFO] Model loaded!\n")


def trigger_beep():
    try:
        requests.get(ALERT_URL, timeout=1)
    except requests.RequestException:
        pass


# ─────────────────────────────────────────
# MAIN STREAM LOOP
# ─────────────────────────────────────────
print(f"[INFO] Connecting to ESP32-CAM at {STREAM_URL} ...")
try:
    r = requests.get(STREAM_URL, stream=True, timeout=5)
except requests.RequestException as e:
    print(f"[ERROR] Failed to connect: {e}")
    exit(1)

bytes_data = b""
alert_cooldown = 0

print("[INFO] Stream connected! Press 'q' to quit.\n")

for chunk in r.iter_content(chunk_size=1024):
    bytes_data += chunk
    a = bytes_data.find(b"\xff\xd8")  # JPEG start marker
    b = bytes_data.find(b"\xff\xd9")  # JPEG end marker

    if a != -1 and b != -1:
        jpg = bytes_data[a : b + 2]
        bytes_data = bytes_data[b + 2 :]

        frame = cv2.imdecode(
            np.frombuffer(jpg, dtype=np.uint8), cv2.IMREAD_COLOR
        )
        if frame is None:
            continue

        frame_resized = cv2.resize(frame, (640, 480))
        results = model(frame_resized, verbose=False)[0]

        person_detected = False

        # Parse detections
        for box in results.boxes:
            class_id = int(box.cls[0])
            confidence = float(box.conf[0])

            if (
                class_id == PERSON_CLASS_ID
                and confidence > CONFIDENCE_THRESHOLD
            ):
                person_detected = True
                x1, y1, x2, y2 = map(int, box.xyxy[0])

                cv2.rectangle(
                    frame_resized, (x1, y1), (x2, y2), (0, 255, 0), 2
                )
                label = f"Person {confidence * 100:.0f}%"
                cv2.putText(
                    frame_resized,
                    label,
                    (x1, max(20, y1 - 10)),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.6,
                    (0, 255, 0),
                    2,
                )

        # Trigger snapshot & buzzer once per cooldown period
        if person_detected and alert_cooldown == 0:
            print("[ALERT] Person detected!")
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            snapshot_path = os.path.join(
                SNAPSHOT_FOLDER, f"person_{timestamp}.jpg"
            )
            cv2.imwrite(snapshot_path, frame_resized)
            print(f"[SNAPSHOT] Saved: {snapshot_path}")

            threading.Thread(target=trigger_beep, daemon=True).start()
            alert_cooldown = COOLDOWN_FRAMES

        if alert_cooldown > 0:
            alert_cooldown -= 1

        # On-screen HUD
        status_text = (
            "PERSON DETECTED!" if person_detected else "Monitoring..."
        )
        status_color = (0, 0, 255) if person_detected else (0, 255, 0)

        cv2.putText(
            frame_resized,
            status_text,
            (10, 30),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.9,
            status_color,
            2,
        )
        cv2.putText(
            frame_resized,
            f"ESP32: {ESP32_IP}",
            (10, 460),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.5,
            (200, 200, 200),
            1,
        )

        cv2.imshow("ESP32-CAM - YOLO Person Detection", frame_resized)

        if cv2.waitKey(1) & 0xFF == ord("q"):
            print("[INFO] Exiting...")
            break

cv2.destroyAllWindows()
print("[INFO] Stream closed.")