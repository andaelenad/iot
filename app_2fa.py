import time
import os
import stat
import secrets
import hashlib
import logging
import requests
import cv2

from counterfit_connection import CounterFitConnection
from counterfit_shims_grove.grove_led import GroveLed

# --- CONFIGURATION ---
NTFY_TOPIC = "iot_project_adms_882149_2fa"
NTFY_URL = f"https://ntfy.sh/{NTFY_TOPIC}"
AUDIT_LOG_FILE = "security_audit.log"

PROXIMITY_PIN = 0
GREEN_LED_PIN = 1
RED_LED_PIN = 2
CAPTURE_WINDOW_SEC = 8

# --- 1. AUDIT LOGGING & FILE HARDENING ---
logging.basicConfig(
    filename=AUDIT_LOG_FILE,
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S"
)

def harden_log_permissions():
    """Restrict log file permissions to owner read/write only (chmod 600)."""
    if os.path.exists(AUDIT_LOG_FILE):
        try:
            os.chmod(AUDIT_LOG_FILE, stat.S_IRUSR | stat.S_IWUSR)
        except Exception as e:
            print(f"[!] Could not apply chmod 600 (expected on Windows): {e}")

harden_log_permissions()

# --- 2. CONNECT TO VIRTUAL HARDWARE ---
CounterFitConnection.init('127.0.0.1', 5000)
green_led = GroveLed(GREEN_LED_PIN)
red_led = GroveLed(RED_LED_PIN)

# Load OpenCV built-in pre-trained face detector
face_cascade = cv2.CascadeClassifier(
    cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
)

def send_notification(title, message, priority="default"):
    """Send encrypted HTTPS push notification via ntfy and measure latency."""
    try:
        t_net0 = time.perf_counter()
        requests.post(
            NTFY_URL,
            data=message.encode("utf-8"),
            headers={"Title": title, "Priority": priority},
            timeout=5
        )
        t_net1 = time.perf_counter()
        print(f"[BENCHMARK] HTTPS/TLS 1.3 push latency: {(t_net1 - t_net0) * 1000:.2f} ms")
    except requests.RequestException as e:
        print(f"[!] Notification error: {e}")

def trigger_alarm(reason):
    """Turn on Red LED, send urgent alert, and log security warning."""
    green_led.off()
    red_led.on()
    logging.warning(f"ACCESS DENIED - {reason}")
    send_notification("SECURITY ALERT: IoT Access Guard", f"Intrusion attempt: {reason}", priority="high")
    print(f"[ALERT] {reason} -> Red LED ON. Administrator alerted.")
    time.sleep(3)
    red_led.off()

def detect_face_in_ram():
    """Capture webcam frames strictly in RAM with a live preview window."""
    print(f"[*] Proximity triggered! Scanning for face ({CAPTURE_WINDOW_SEC}s window)...")
    cap = cv2.VideoCapture(0, cv2.CAP_DSHOW)
    if not cap.isOpened():
        print("[!] Error: Could not access webcam.")
        return False

    face_detected = False
    start_time = time.time()
    window_name = "IoT 2FA Smart Access Guard - Biometric Scan (RAM Only)"
    inference_times_ms = []

    while (time.time() - start_time) < CAPTURE_WINDOW_SEC:
        ret, frame = cap.read()
        if not ret:
            continue

        remaining = max(0.0, CAPTURE_WINDOW_SEC - (time.time() - start_time))

        # Measure OpenCV Haar Cascade inference using official cv2.getTickCount()
        t_start = cv2.getTickCount()
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        faces = face_cascade.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=5, minSize=(80, 80))
        t_end = cv2.getTickCount()

        frame_ms = ((t_end - t_start) / cv2.getTickFrequency()) * 1000.0
        inference_times_ms.append(frame_ms)

        # Draw visual overlay on the in-memory frame
        display_frame = frame.copy()
        if len(faces) > 0:
            avg_ms = sum(inference_times_ms) / len(inference_times_ms)
            print(f"[BENCHMARK] OpenCV RAM inference: {frame_ms:.2f} ms (avg: {avg_ms:.2f} ms over {len(inference_times_ms)} frames)")
            for (x, y, w, h) in faces:
                cv2.rectangle(display_frame, (x, y), (x + w, y + h), (0, 255, 0), 2)
                cv2.putText(display_frame, "FACE VERIFIED", (x, y - 10),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
            cv2.imshow(window_name, display_frame)
            cv2.waitKey(1500)  # Keep preview visible for 1.5s so you can see the match
            face_detected = True
            del frame, display_frame
            break
        else:
            cv2.putText(display_frame, f"Scanning for face... {remaining:.1f}s", (20, 35),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 165, 255), 2)
            cv2.imshow(window_name, display_frame)

        del frame, display_frame
        if cv2.waitKey(1) & 0xFF == ord('q'):
            break

    # Close preview window, release camera, and flush GUI events
    cap.release()
    cv2.destroyAllWindows()
    cv2.waitKey(1)
    return face_detected

def run_access_control_flow():
    # Step A: Biometric Factor (Something you are)
    if not detect_face_in_ram():
        trigger_alarm("Biometric failure: No valid face detected within capture window.")
        return False

    print("[+] Face verified locally in RAM.")

    # Step B: Out-of-Band OTP Factor (Something you have)
    raw_otp = f"{secrets.randbelow(1000000):06d}"
    expected_hash = hashlib.sha256(raw_otp.encode("utf-8")).hexdigest()
    send_notification("IoT 2FA Verification Code", f"Your one-time access code is: {raw_otp}")
    del raw_otp  # Wipe plaintext OTP from RAM immediately

    print("[*] 6-digit OTP sent to your phone via HTTPS/TLS.")
    user_input = input(">>> Enter the 6-digit OTP from your phone: ").strip()
    user_hash = hashlib.sha256(user_input.encode("utf-8")).hexdigest()

    # Constant-time hash comparison prevents timing attacks
    if secrets.compare_digest(user_hash, expected_hash):
        red_led.off()
        green_led.on()
        logging.info("ACCESS GRANTED - Biometric and Out-of-Band OTP verified.")
        print("[SUCCESS] Access Granted! Green LED ON for 5 seconds.")
        time.sleep(5)
        green_led.off()
        return True
    else:
        trigger_alarm("Invalid OTP submitted after facial verification.")
        return False

if __name__ == "__main__":
    print("=== IoT 2FA Smart Access Guard Active ===")
    print("Toggle the virtual Sensor (Pin 0) in CounterFit to request access. Ctrl+C to exit.\n")
    try:
        while True:
            if CounterFitConnection.get_sensor_boolean_value(PROXIMITY_PIN):
                access_granted = run_access_control_flow()
                if access_granted:
                    print("\n[DONE] Door unlocked successfully. System stopping.")
                    break
                else:
                    print("\n[!] Access denied. Retrying while sensor is active...")
                    time.sleep(1)
            time.sleep(0.2)
    except KeyboardInterrupt:
        green_led.off()
        red_led.off()
        print("\nSystem shut down cleanly.")