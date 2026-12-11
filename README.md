# IoT 2FA Smart Access Guard

> **Privacy-by-design physical access control prototype** combining local Edge biometric presence verification (**Factor 1**) with an encrypted Out-of-Band (OOB) One-Time Password (**Factor 2**) delivered over HTTPS/TLS via `ntfy.sh`.

![Python](https://img.shields.io/badge/Python-3.11-3776AB?logo=python&logoColor=white)
![OpenCV](https://img.shields.io/badge/OpenCV-4.10.0.84-5C3EE8?logo=opencv&logoColor=white)
![NumPy](https://img.shields.io/badge/NumPy-1.26.4-013243?logo=numpy&logoColor=white)
![Hardware Sim](https://img.shields.io/badge/CounterFit-Virtual%20GPIO-0078D4)
![Security](https://img.shields.io/badge/Auth-2FA%20%2B%20Edge%20CV-16A34A)

---

## Overview

Traditional cloud-connected smart locks stream raw camera frames to remote servers—introducing latency, breaking during outages, and exposing sensitive biometric imagery.

**IoT 2FA Smart Access Guard** keeps all vision processing strictly at the Edge:

- **Zero Persistent Storage:** Webcam frames are captured into volatile RAM as NumPy arrays, converted to grayscale, evaluated with OpenCV's Haar Cascade classifier, and explicitly freed (`del frame`, `display_frame`). Nothing is written to disk or sent over the network.
- **Event-Driven Resource Activation:** The controller stays in a low-power polling loop on **Pin 0** (proximity sensor) and only activates the webcam for an **8-second capture window** when triggered.
- **Trust Boundary Separation:**
  - **Factor 1 (Presence):** Local OpenCV face detection confirms a human is at the door.
  - **Factor 2 (Possession):** A 6-digit OTP is pushed over TLS to the administrator's smartphone via `ntfy.sh`.

---

## Architecture & Virtual Hardware

Hardware abstraction is handled locally via **Microsoft CounterFit** (`127.0.0.1:5000`), emulating a Raspberry Pi Grove Base Hat so the project can be tested deterministically without breadboards or soldering.

| Pin | Component | Type | Role |
| :-: | :--- | :--- | :--- |
| `0` | Proximity Sensor | Boolean Input | IR motion detector / doorbell trigger |
| `1` | Door Relay Indicator | Green LED Output | Electromagnetic strike lock (energized for 5s on unlock) |
| `2` | Intrusion Alarm Indicator | Red LED Output | Security siren on timeout or invalid OTP |

> **Migrating to physical Raspberry Pi:** Swap `counterfit_connection` / `counterfit_shims_grove` imports for `grove.gpio`—the core security logic stays intact.

---

## Protocols & Security Controls

| Subsystem | Protocol / Layer | Endpoint | Security & Operational Role |
| :--- | :--- | :--- | :--- |
| Edge App ↔ Virtual GPIO | HTTP / WebSockets (TCP) | `127.0.0.1:5000` | Local loopback IPC between controller and CounterFit |
| Edge App ↔ Webcam | USB UVC / DirectShow | Device Index `0` | Hardware capture into volatile RAM; zero network exposure |
| Edge App ↔ Push Broker | HTTPS (TLS 1.2/1.3) | `https://ntfy.sh/<topic>` | Encrypted outbound POST for 6-digit OTP & intrusion alerts |
| Edge App ↔ Audit Log | POSIX / NTFS File I/O | `security_audit.log` | Append-only local event log (`chmod 600` owner-only R/W) |

---

## Quick Start (Two-Terminal Workflow)

CounterFit acts as the hardware server and `app_2fa.py` runs as the controller.

### Terminal 1 — Environment & CounterFit Server

```powershell
mkdir C:\Users\Anda\iot_2fa_guard
cd C:\Users\Anda\iot_2fa_guard
py -3.11 -m venv venv
venv\Scripts\activate
pip install CounterFit counterfit-shims-grove "Werkzeug<3.0" "numpy==1.26.4" "opencv-python==4.10.0.84" requests
counterfit
Open http://127.0.0.1:5000 and create the three virtual devices:

Sensors: Boolean, Pin 0 (Proximity trigger)

Actuators: LED, Pin 1, Color Green (Door unlock relay)

Actuators: LED, Pin 2, Color Red (Intrusion alarm)

Terminal 2 — Launch Security Controller
PowerShell
cd C:\Users\Anda\iot_2fa_guard
venv\Scripts\activate
python app_2fa.py
Once running, CounterFit's top-right badge switches from Disconnected to Connected, and the polling loop begins.

Engineering Troubleshooting (Windows 10 Build 19042)
Real-world dependency conflicts encountered during deployment and their verified fixes:

Python 3.13 removed ssl.wrap_socket (AttributeError in eventlet/green/ssl.py)

Cause: CounterFit (0.1.4.dev9) relies on eventlet==0.33.3, which breaks on Python 3.12/3.13.

Fix: Install Python 3.11.9 side-by-side (winget install Python.Python.3.11) and isolate with py -3.11 -m venv venv.

Flask 2.1.2 × Werkzeug 3.x (ImportError: url_quote)

Cause: Werkzeug 3.1.x removed url_quote expected by Flask 2.1.2.

Fix: Pin "Werkzeug<3.0".

OpenCV 5.x + NumPy 2.x silent native load failure (CascadeClassifier missing)

Cause: Unpinned installs pulled opencv-python==5.1.0.95 with numpy==2.4.6, failing to initialize the .pyd extension cleanly on Windows 10 Build 19042.

Fix: Pin the LTS pair "numpy==1.26.4" and "opencv-python==4.10.0.84".

Windows Media Foundation camera error (-1072875772)

Cause: Default CAP_MSMF frame grabbing failed during negotiation.

Fix: Use DirectShow explicitly: cv2.VideoCapture(0, cv2.CAP_DSHOW).
