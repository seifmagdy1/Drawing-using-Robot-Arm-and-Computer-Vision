"""
config/settings.py
==================
Centralised configuration for the AirDraw Robot path-planning system.

Servo calibration notes
-----------------------
The ServoMapper uses a home-relative formula:

    servo_angle = home_servo + direction * (ik_angle - ik_angle_at_home)

• home_servo  — physical servo angle when the arm is at the home position
                (read from the ESP32 HOME_* constants).
• direction   — +1 or −1 depending on which way each servo is mounted.
                Tune by sending a small positive delta and watching which
                direction the arm moves:
                  +1 → CCW motion matches increasing IK angle
                  −1 → reverse

Workspace coordinate system (viewed from above)
-------------------------------------------------
        Y  (forward / reach)
        ^
        |      [drawing area centred at (workspace_cx, workspace_cy)]
        |
        O ──────> X  (right)
    (shoulder joint = origin)
"""

import os
from dataclasses import dataclass


@dataclass
class Settings:

    # ── WebSocket ────────────────────────────────────────────────────────────
    esp32_ip:           str   = "192.168.4.1"
    esp32_port:         int   = 81
    ws_reconnect_delay: float = 1.0
    ws_max_delay:       float = 30.0

    # ── Camera ───────────────────────────────────────────────────────────────
    camera_index:  int = 0
    camera_width:  int = 1280
    camera_height: int = 720
    camera_fps:    int = 30

    # ── MediaPipe (used only when gesture mode is active) ────────────────────
    mp_max_hands:       int   = 1
    mp_detection_conf:  float = 0.7
    mp_tracking_conf:   float = 0.6

    # ── Robot kinematics ─────────────────────────────────────────────────────
    L1:        float = 12.0   # shoulder → elbow link length (cm)
    L2:        float = 12.0   # elbow    → pen tip  (cm, use mid-range 10–13)
    elbow_up:  bool  = True   # True = elbow-up IK solution

    # Physical joint limits (degrees, at the servo output)
    shoulder_min: float = 30.0
    shoulder_max: float = 150.0
    elbow_min:    float = 20.0
    elbow_max:    float = 160.0

    # ── Servo calibration ────────────────────────────────────────────────────
    # Physical servo angles at the home / ready position
    shoulder_home_servo: float = 90.0   # matches ESP32 HOME_SHOULDER
    elbow_home_servo:    float = 80.0   # matches ESP32 HOME_ELBOW

    # Sign convention: +1 or -1 — tune during first-run calibration
    shoulder_servo_dir: float = 1.0
    elbow_servo_dir:    float = -1.0

    # Fixed wrist angle while drawing (degrees)
    wrist_fixed_angle: float = 150.0    # matches ESP32 HOME_WRIST

    # Pen servo angles
    pen_up_angle:   float = 140.0       # matches ESP32 PEN_UP_ANGLE
    pen_down_angle: float = 0.0         # matches ESP32 PEN_DOWN_ANGLE

    # ── Workspace ────────────────────────────────────────────────────────────
    # Centre of the drawing area in arm coordinates (cm from shoulder joint).
    # Default puts the arm at a comfortable mid-range forward position.
    workspace_cx: float = 0.0
    workspace_cy: float = 14.0

    # Safety margin inside the reachable annulus (cm)
    workspace_margin: float = 1.0

    # ── Shape sizes ──────────────────────────────────────────────────────────
    square_side_cm:    float = 6.0
    circle_radius_cm:  float = 3.0
    triangle_side_cm:  float = 6.0

    # ── Trajectory ───────────────────────────────────────────────────────────
    circle_n_steps:    int   = 36    # waypoints around the circle
    polygon_n_per_side: int  = 20    # waypoints per polygon side
    max_step_cm:       float = 0.5   # densify threshold (cm per segment)

    # ── Display ───────────────────────────────────────────────────────────────
    show_fps:       bool  = True
    show_skeleton:  bool  = True
    hud_alpha:      float = 0.55

    # ── Logging ──────────────────────────────────────────────────────────────
    log_level: str = "INFO"
    log_file:  str = "logs/airdraw.log"

    def __init__(self, args=None):
        """Merge CLI args and environment variables over dataclass defaults."""
        if args:
            if getattr(args, "esp32_ip",   None): self.esp32_ip   = args.esp32_ip
            if getattr(args, "esp32_port", None): self.esp32_port = args.esp32_port
            if getattr(args, "debug",      False): self.log_level  = "DEBUG"

        self.esp32_ip   = os.getenv("ESP32_IP",   self.esp32_ip)
        self.esp32_port = int(os.getenv("ESP32_PORT", self.esp32_port))

    @property
    def ws_url(self) -> str:
        return f"ws://{self.esp32_ip}:{self.esp32_port}"
