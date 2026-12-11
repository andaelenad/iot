This project implements the IoT 2FA Smart Access Guard:
a multi-factor, privacy-by-design physical access control prototype. The system combines
Edge Computing for local biometric presence verification (Factor 1: something you are) with
an encrypted Out-of-Band (OOB) One-Time Password (OTP) delivered over HTTPS/TLS to
the administrator’s smartphone (Factor 2: something you have).
2 IoT Architecture, Edge Computing, and Protocol Stack
2.1 Role of Edge Computing and Privacy by Design
In a naive cloud-centric IoT architecture, raw webcam frames would be transmitted over
the network to a remote server for facial detection. That approach introduces high net-
work latency, fails completely during internet outages, and exposes sensitive biometric
imagery to interception or cloud breaches.
In the IoT 2FA Smart Access Guard, all computer vision processing is executed strictly
at the Edge (on the local Raspberry Pi / host workstation):
• Zero Persistent Storage: Webcam frames are captured directly into volatile Random
Access Memory (RAM) as NumPy arrays, converted to grayscale, evaluated locally
by OpenCV’s Haar Cascade classifier, and immediately deallocated from memory via
explicit reference deletion (del frame, display_frame). No image or video file is
ever written to disk or transmitted over any network interface.
• Event-Driven Resource Activation: Rather than polling the camera continuously,
the Edge node remains in a low-power polling loop monitoring the proximity sensor
(Pin 0). The webcam hardware is powered on exclusively for an 8-second capture
window upon physical trigger.
• Trust Boundary Separation: Factor 1 (OpenCV face detection) enforces physical hu-
man presence at the doorway, neutralizing remote or automated trigger attacks. Fac-
tor 2 (6-digit OTP) enforces cryptographic user identity via out-of-band device posses-
sion. Even if an unauthorized person stands before the camera, entry is impossible
without simultaneous physical possession of the unlocked smartphone receiving the
ntfy push channel.
2
2.2 Hardware Virtualization via Microsoft CounterFit
To guarantee deterministic testing and hardware abstraction without soldering physical
breadboards, the prototype uses Microsoft CounterFit running locally on 127.0.0.1:5000.
CounterFit emulates the General Purpose Input/Output (GPIO) interface of a Raspberry Pi
Grove Base Hat through a local web dashboard and REST/WebSocket API:
• Proximity Sensor (Pin 0 – Boolean Input): Simulates an infrared (IR) motion detec-
tor or physical doorbell button mounted outside the secured door.
• Door Relay Indicator (Pin 1 – Green LED Output): Simulates an electromagnetic
strike lock relay. When energized for 5 seconds, the physical door latch is released.
• Intrusion Alarm Indicator (Pin 2 – Red LED Output): Simulates an audible/visual
security siren triggered upon biometric timeout or invalid OTP entry.
Because the Python control application interacts with hardware through counterfit_connection
and counterfit_shims_grove, migrating the codebase to a physical Raspberry Pi re-
quires changing only the import statements to grove.gpio, leaving the core security logic
intact.
2.3 Communication Protocols and Cryptographic Primitives
Table 1: End-to-End Network Protocols and Security Controls
Subsystem Link Protocol /
Layer
Endpoint Security & Operational Role
Edge App ↔ Vir-
tual GPIO
HTTP / Web-
Sockets (TCP)
127.0.0.1:5000 Local loopback IPC between
Python controller and Counter-
Fit hardware simulator.
Edge App ↔ We-
bcam
USB UVC / Di-
rectShow
Local Device Index
0
Hardware-level video capture
into volatile RAM; zero network
exposure.
Edge App ↔
Push Broker
HTTPS (TLS
1.2/1.3)
https://ntfy.sh/<topic>Encrypted outbound POST
request delivering the 6-digit
OTP and high-priority intrusion
alerts.
Edge App ↔ Au-
dit Log
POSIX / NTFS
File I/O
security_audit.logAppend-only local event
logging hardened with owner-
only read/write permissions
(chmod 600).
3 Environment Setup, Dependency Resolution, and Engineer-
ing Troubleshooting
Deploying an IoT hardware simulation stack on a modern Windows 10 (Build 19042) work-
station surfaced four real-world system administration and dependency compatibility chal-
lenges. Documenting their root causes and resolutions is essential for reproducible de-
ployment:
3
1. Python 3.13 Removal of ssl.wrap_socket vs. CounterFit: The host worksta-
tion initially had Python 3.13 installed globally. Launching counterfit immediately
failed with AttributeError: module 'ssl' has no attribute 'wrap_socket'
inside eventlet/green/ssl.py. Python 3.12 and 3.13 removed the deprecated
ssl.wrap_socket() function in favor of ssl.SSLContext.wrap_socket(), whereas
CounterFit (0.1.4.dev9) depends on eventlet==0.33.3. Resolution: Installed Python
3.11.9 side-by-side via winget install Python.Python.3.11 and isolated the
project inside a dedicated Python 3.11 virtual environment (py -3.11 -m venv venv).
2. Flask 2.1.2 and Werkzeug 3.x Incompatibility: CounterFit pins Flask==2.1.2,
which imports url_quote from werkzeug.urls. By default, pip installed Werkzeug
3.1.x, where url_quote was removed, causing an ImportError. Resolution: Pinned
"Werkzeug<3.0" inside the virtual environment during installation.
3. OpenCV 5.x + NumPy 2.x Native Binary Loading Failure: Installing unpinned opencv-
python pulled version 5.1.0.95 alongside numpy 2.4.6. On Windows 10 Build
19042, the compiled C++ .pyd extension failed to initialize silently, leaving the cv2
namespace empty (AttributeError: module 'cv2' has no attribute 'CascadeClassif
Resolution: Uninstalled both packages and pinned the verified long-term support
pair "numpy==1.26.4" and "opencv-python==4.10.0.84".
4. Windows Media Foundation (MSMF) Camera Error (-1072875772): Calling cv2.VideoCapture(
defaulted to Windows Media Foundation (CAP_MSMF), which repeatedly failed to grab
frames with CvCapture_MSMF::grabFrame error: -1072875772. Resolution: Ex-
plicitly specified the DirectShow backend via cv2.VideoCapture(0, cv2.CAP_DSHOW),
eliminating MSMF negotiation errors and enabling immediate frame capture into
RAM.
4 Step-by-Step Operational Workflow (Two-Terminal Architec-
ture)
Because CounterFit acts as a hardware server and app_2fa.py acts as the embedded
controller firmware, the system operates across two synchronized terminal sessions and
a browser interface:
C:\Users\Anda> mkdir C:\Users\Anda\iot_2fa_guard
C:\Users\Anda> cd C:\Users\Anda\iot_2fa_guard
C:\Users\Anda\iot_2fa_guard> py -3.11 -m venv venv
C:\Users\Anda\iot_2fa_guard> venv\Scripts\activate
(venv) C:\Users\Anda\iot_2fa_guard> pip install CounterFit counterfit-shims-grove "
Werkzeug<3.0" "numpy==1.26.4" "opencv-python==4.10.0.84" requests
(venv) C:\Users\Anda\iot_2fa_guard> counterfit
Listing 1: Terminal 1: Initializing the Virtual Environment and Starting CounterFit
Once CounterFit is listening on http://127.0.0.1:5000, the three virtual compo-
nents are instantiated in the web UI:
• Sensors panel: Type = Boolean, Pin = 0 (Proximity trigger).
• Actuators panel: Type = LED, Pin = 1, Color = Green (Door unlock relay).
• Actuators panel: Type = LED, Pin = 2, Color = Red (Intrusion alarm).
In a second terminal window, the security controller is launched:
4
C:\Users\Anda> cd C:\Users\Anda\iot_2fa_guard
C:\Users\Anda\iot_2fa_guard> venv\Scripts\activate
(venv) C:\Users\Anda\iot_2fa_guard> python app_2fa.py
Listing 2: Terminal 2: Launching the IoT 2FA Smart Access Guard Controller
Upon execution, CounterFit’s top-right status badge switches from Disconnected to Con-
nected, and the controller enters its hardware polling loop.
