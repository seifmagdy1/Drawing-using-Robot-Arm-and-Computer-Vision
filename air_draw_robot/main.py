"""
AirDraw Robot — CV Drawing Controller
======================================
Draw with your index finger on the camera feed.
The system classifies what you drew, then sends the shape name
and dimensions to the ESP32, which draws it directly.

Flow:
  Camera → finger draws on screen → contour → classify →
  shape name + dims → ESP32 → servo motion

Keyboard controls:
  D       → toggle draw mode  (point finger to paint)
  SPACE   → classify drawing → send to robot
  C       → clear canvas
  H       → home position
  Q / ESC → quit
"""
from __future__ import annotations

import argparse
import logging
import time
from typing import Optional

import cv2
import numpy as np

from config.settings import Settings
from src.communication.websocket_client import RobotWebSocketClient
from src.tracking.hand_tracker import HandTracker
from src.utils.drawing_canvas import DrawingCanvas
from src.vision.shape_detector import classify_drawing, draw_classification_debug
from src.utils.logger import setup_logger

log = logging.getLogger(__name__)


# ── Shape dimensions ──────────────────────────────────────────────────────────
# Maps each shape name to the kwargs sent to the ESP32 firmware.
# Adjust these to change the physical size drawn by the arm.

SHAPE_DIMS = {
    "square":   {"size": 1.5},
    "circle":   {"r": 0.5, "cx": 2.5, "cy": 0.75},
    "triangle": {"size": 2.0},
    "moon":     {"r": 1.5},
}


# ── Main ──────────────────────────────────────────────────────────────────────

def main() -> None:
    parser = argparse.ArgumentParser(description="AirDraw Robot CV Controller")
    parser.add_argument("--no-camera",   action="store_true")
    parser.add_argument("--no-ws",       action="store_true")
    parser.add_argument("--esp32-ip",    default=None)
    parser.add_argument("--esp32-port",  default=None, type=int)
    parser.add_argument("--debug",       action="store_true")
    args = parser.parse_args()

    cfg = Settings(args)
    setup_logger(cfg.log_level)
    log.info("AirDraw Robot starting …")

    # ── WebSocket ─────────────────────────────────────────────────────────────
    ws: Optional[RobotWebSocketClient] = None
    if not args.no_ws:
        ws = RobotWebSocketClient(cfg.ws_url, cfg.ws_reconnect_delay, cfg.ws_max_delay)
        ws.start()

    # ── Camera ────────────────────────────────────────────────────────────────
    use_camera = not args.no_camera
    cap = tracker = None

    if use_camera:
        cap = cv2.VideoCapture(cfg.camera_index)
        cap.set(cv2.CAP_PROP_FRAME_WIDTH,  cfg.camera_width)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, cfg.camera_height)
        cap.set(cv2.CAP_PROP_FPS,          cfg.camera_fps)
        if not cap.isOpened():
            log.warning("Cannot open camera — falling back to no-camera mode")
            use_camera = False
            cap = None
        else:
            tracker = HandTracker(cfg)

    canvas      = DrawingCanvas(cfg)
    blank_frame = np.zeros((cfg.camera_height, cfg.camera_width, 3), np.uint8)

    # ── Drawing state ─────────────────────────────────────────────────────────
    draw_mode  = False
    draw_mask  = np.zeros((cfg.camera_height, cfg.camera_width), dtype=np.uint8)
    last_tip:  Optional[Tuple[int, int]] = None
    prev_gesture: str = "none"

    # Feedback after classification
    detected_shape: Optional[str] = None
    detect_msg_end: float         = 0.0

    status     = "IDLE"
    last_shape: Optional[str] = None

    log.info("Ready.  D=Draw  SPACE=Classify+Send  C=Clear  H=Home  Q=Quit")

    while True:
        # ── Frame ─────────────────────────────────────────────────────────────
        if use_camera and cap:
            ret, frame = cap.read()
            frame = cv2.flip(frame, 1) if ret else blank_frame.copy()
        else:
            frame = blank_frame.copy()

        h_frame, w_frame = frame.shape[:2]

        # ── Hand tracking ─────────────────────────────────────────────────────
        track = None
        if tracker:
            track = tracker.process(frame)

        # ── Paint on draw mask when draw mode + index finger up ───────────────
        cur_gesture = track.gesture if (track and track.detected) else "none"

        if draw_mode and track and track.detected and cur_gesture == "drawing":
            if track.index_tip:
                px, py = track.index_tip
                tip    = (px, py)
                if last_tip is not None:
                    cv2.line(draw_mask, last_tip, tip, 255, 18)
                cv2.circle(draw_mask, tip, 9, 255, -1)
                last_tip = tip
                status   = "DRAWING..."
        else:
            last_tip = None   # lift pen when finger not in drawing pose

        # ── Overlay drawing mask onto frame ───────────────────────────────────
        if draw_mode and np.any(draw_mask):
            colored             = np.zeros_like(frame)
            colored[draw_mask > 0] = (0, 220, 255)   # cyan stroke
            cv2.addWeighted(frame, 1.0, colored, 0.6, 0, frame)

        # ── Show debug contour after classify ─────────────────────────────────
        if detected_shape and time.monotonic() < detect_msg_end:
            draw_classification_debug(frame, draw_mask, detected_shape)

        # ── Auto-reset status when ESP32 sends "done" ────────────────────────
        if ws and not ws.robot_busy and status.startswith("DRAWING  "):
            status = "DRAW MODE — point finger to draw" if draw_mode else "IDLE"

        # ── FIST gesture → trigger classify (leading-edge only) ───────────────
        trigger_classify = False
        if draw_mode and cur_gesture == "fist" and prev_gesture != "fist":
            trigger_classify = True
        prev_gesture = cur_gesture

        # ── Keyboard ──────────────────────────────────────────────────────────
        key = cv2.waitKey(1) & 0xFF

        if key in (27, ord("q")):
            break

        # D — toggle draw mode
        if key == ord("d"):
            draw_mode = not draw_mode
            draw_mask[:] = 0
            last_tip       = None
            detected_shape = None
            status = "DRAW MODE — point finger to draw" if draw_mode else "IDLE"
            log.info("Draw mode: %s", "ON" if draw_mode else "OFF")

        # SPACE — classify and send
        if key == ord(" ") and draw_mode:
            trigger_classify = True

        # ── Classify + send ───────────────────────────────────────────────────
        if trigger_classify:
            if ws and ws.robot_busy:
                pass   # client already logs "SKIP: robot busy"
            elif not np.any(draw_mask):
                status = "Canvas is empty — draw first"
            else:
                shape = classify_drawing(draw_mask)
                if shape:
                    detected_shape = shape
                    detect_msg_end = time.monotonic() + 2.0
                    log.info("Classified: %s", shape)

                    dims = SHAPE_DIMS.get(shape, {})
                    if ws:
                        sent = ws.send_shape(shape, **dims)
                        if sent:
                            status = f"DRAWING  {shape.upper()}"
                    else:
                        log.info("[DRY RUN] %s  dims=%s", shape, dims)
                        status = f"DRY RUN  {shape.upper()}"
                    last_shape = shape

                    draw_mask[:] = 0
                    last_tip = None
                else:
                    status = "Could not classify — draw again"
                    log.warning("Shape classification failed")

        # C — clear canvas
        if key == ord("c") and draw_mode:
            draw_mask[:] = 0
            last_tip       = None
            detected_shape = None
            status = "DRAW MODE — point finger to draw"
            log.info("Canvas cleared")

        # H — home
        if key == ord("h"):
            if ws:
                ws.send_command("home")
            status = "HOMING"
            log.info("→ home")

        # ── Render HUD ────────────────────────────────────────────────────────
        canvas.render(
            frame,
            connected      = ws.connected if ws else False,
            last_shape     = last_shape,
            status         = status,
            track_result   = track,
            draw_mode      = draw_mode,
            detected_shape = detected_shape if time.monotonic() < detect_msg_end else None,
        )
        cv2.imshow("AirDraw Robot", frame)

    # ── Cleanup ───────────────────────────────────────────────────────────────
    if cap:
        cap.release()
    cv2.destroyAllWindows()
    if ws:
        ws.stop()
    log.info("AirDraw Robot stopped.")


if __name__ == "__main__":
    main()
