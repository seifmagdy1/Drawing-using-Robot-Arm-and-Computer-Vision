# AirDraw Robot 🤖✍️

> Draw shapes in the air with your finger → robotic arm draws them physically.

---

## Overview

AirDraw Robot tracks your index finger via webcam, classifies the drawn gesture into one of four shapes, and sends a plain-text command to an ESP32 robotic arm controller over WebSocket.

```
[ Webcam ]
     ↓
[ MediaPipe Hand Tracking ]
     ↓
[ Extract Index Finger Path (landmark 8) ]
     ↓
[ Kalman + Moving-Average Smoothing ]
     ↓
[ Shape Classification Engine ]
     │   Rule-based (geometric features)
     │   + ML ensemble (KNN + SVM, online learning)
     ↓
[ WebSocket Send — plain string only ]
     ↓
[ ESP32 WebSocket Server :81 ]
     ↓
[ Robot Arm Executes Command ]
```

---

## Shapes Supported

| Shape | ESP32 Command | Description |
|-------|---------------|-------------|
| Circle | `cmdCircle()` | Closed oval / round gesture |
| Square | `cmdSquare()` | 4-sided closed polygon |
| Triangle | `cmdTriangle()` | 3-sided closed polygon |
| Moon | `cmdMoon()` | Open crescent curve |

---

## Project Structure

```
air_draw_robot/
│
├── main.py                         ← Entry point
│
├── config/
│   ├── __init__.py
│   └── settings.py                 ← All tuneable parameters
│
├── src/
│   ├── tracking/
│   │   ├── __init__.py
│   │   └── hand_tracker.py         ← MediaPipe hand + gesture detection
│   │
│   ├── classification/
│   │   ├── __init__.py
│   │   └── shape_classifier.py     ← Feature extraction + rule + ML classifier
│   │
│   ├── communication/
│   │   ├── __init__.py
│   │   └── websocket_client.py     ← Async ESP32 WebSocket client
│   │
│   └── utils/
│       ├── __init__.py
│       ├── smoother.py             ← Kalman + moving-average filter
│       ├── drawing_canvas.py       ← OpenCV HUD renderer
│       └── logger.py               ← Logging setup
│
├── esp32_firmware/
│   └── AirDrawRobot.ino            ← Complete ESP32 Arduino sketch
│
├── tools/
│   ├── collect_training_data.py    ← Interactive ML training data collector
│   └── evaluate_classifier.py     ← Classifier accuracy benchmark
│
├── tests/
│   ├── __init__.py
│   ├── test_classifier.py          ← Unit tests for shape classifier
│   └── test_websocket_client.py   ← Unit tests for WS client
│
├── assets/                         ← Saved ML model + training data
├── logs/                           ← Runtime logs
├── docs/                           ← Extra documentation
│
├── requirements.txt
└── README.md
```

---

## Installation

### 1. Python environment

```bash
git clone <repo>
cd air_draw_robot

python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate

pip install -r requirements.txt
```

### 2. ESP32 firmware

1. Open `esp32_firmware/AirDrawRobot.ino` in Arduino IDE.
2. Install libraries via Library Manager:
   - `WebSockets` by Markus Sattler
   - `ESP32Servo` by Kevin Harrington
3. Select board: **ESP32 Dev Module**
4. Upload firmware.

---

## Usage

### Basic run (with WebSocket)

```bash
python main.py
```

### Dry-run (no ESP32 needed)

```bash
python main.py --no-ws
```

### Debug mode

```bash
python main.py --debug --no-ws
```

### Custom ESP32 address

```bash
python main.py --esp32-ip 192.168.4.1 --esp32-port 81
```

### Different camera index

```bash
python main.py --camera 1
```

---

## Controls

| Key | Action |
|-----|--------|
| `SPACE` | Finalise drawing + classify + send |
| `C` | Clear current trajectory |
| `D` | Toggle gesture / key-only drawing mode |
| `ESC` / `Q` | Quit |

**Gesture mode** (default when `key_only_mode = False`):
- Point with index finger → draw
- Make a fist for 8+ frames → classify

---

## Shape Classification Pipeline

### Feature Extraction (12 features)

| # | Feature | Description |
|---|---------|-------------|
| 0 | `radius_variance` | Variance of distances from centroid → low = circle |
| 1 | `aspect_ratio` | Width/height ratio (always ≤ 1) |
| 2 | `corner_count` | Sharp directional changes |
| 3 | `edge_count` | RDP-simplified line segments |
| 4 | `convexity` | Hull perimeter / curve perimeter |
| 5 | `solidity` | Curve area / hull area |
| 6-8 | `hu_1..3` | Log-scaled Hu moments |
| 9 | `symmetry_x` | Left-right symmetry score |
| 10 | `open_ratio` | Start-end distance / arc length |
| 11 | `direction_changes` | X-direction reversals (crescent indicator) |

### Stage 1: Rule-based classifier (always active)

Shape-specific rules using thresholds on extracted features.

### Stage 2: ML ensemble (activates after 8 samples per class)

- **KNN** (k=5 nearest neighbours)
- **SVM** (RBF kernel, auto-tuned C and γ)
- **Ensemble**: 60% ML + 40% rules. When KNN and SVM agree, confidence is boosted.

### Online learning

Every SPACE keypress feeds the trajectory into the ML training buffer.
After 8 labelled samples per class the model auto-retrains and saves to `assets/classifier_model.pkl`.

---

## Training Data Collection

```bash
python tools/collect_training_data.py
```

- Draw shapes, press `1`/`2`/`3`/`4` to set label, `SPACE` to save.
- Dataset saved to `assets/training_dataset.json`.

---

## Classifier Evaluation

```bash
python tools/evaluate_classifier.py
```

Prints confusion matrix and per-class accuracy using synthetic test shapes.

---

## Running Tests

```bash
pip install pytest pytest-asyncio
python -m pytest tests/ -v
```

---

## Configuration

All parameters in `config/settings.py`. Key values:

```python
esp32_ip   = "192.168.4.1"
esp32_port = 81

mp_detection_conf = 0.7      # MediaPipe confidence
mp_tracking_conf  = 0.6

min_points        = 30       # minimum points to attempt classification
smoother_window   = 7        # moving-average window
kalman_enabled    = True

# Shape thresholds
circle_variance_max  = 0.04
square_aspect_min    = 0.65
```

Override via CLI flags or environment variables `ESP32_IP` / `ESP32_PORT`.

---

## ESP32 WiFi Setup

The ESP32 creates its own WiFi access point:

| Setting | Value |
|---------|-------|
| SSID | `AirDrawRobot` |
| Password | `robot1234` |
| IP | `192.168.4.1` |
| WebSocket port | `81` |

Connect your PC to this network before running Python.

---

## Communication Protocol

Python sends **only** a bare UTF-8 string with no extra formatting:

```
square
circle
triangle
moon
```

ESP32 receives and dispatches:

```cpp
if      (msg == "square")   cmdSquare();
else if (msg == "circle")   cmdCircle();
else if (msg == "triangle") cmdTriangle();
else if (msg == "moon")     cmdMoon();
```

---

## Architecture Decisions

- **Async WebSocket** in a background thread so the main video loop is never blocked.
- **Auto-reconnect** with exponential back-off keeps the link resilient.
- **Online ML** means the classifier improves with every use session without restarting.
- **Kalman + MA smoothing** is applied both real-time (live preview) and batch (before classification), ensuring jitter doesn't affect accuracy.
- **No coordinates sent to ESP32** — Python is exclusively responsible for perception and classification; all motion planning stays on the ESP32.

---

## License

MIT — free to use and modify.
