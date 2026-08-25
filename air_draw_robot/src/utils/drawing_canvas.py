"""
src/utils/drawing_canvas.py
============================
OpenCV HUD for the AirDraw Robot CV controller.
"""
from __future__ import annotations

import time
from typing import Optional

import cv2
import numpy as np

from config.settings import Settings

FONT    = cv2.FONT_HERSHEY_DUPLEX
FONT_SM = cv2.FONT_HERSHEY_SIMPLEX
AA      = cv2.LINE_AA

SHAPE_COLORS = {
    "square":   (0,   200, 255),
    "circle":   (0,   255, 120),
    "triangle": (255, 140,   0),
}

STATUS_COLORS = {
    "IDLE":    (120, 120, 120),
    "DRAWING": (0,   220,  80),
    "HOMING":  (255, 200,   0),
    "DRY RUN": (200, 180,  50),
}


class DrawingCanvas:

    def __init__(self, cfg: Settings):
        self.cfg      = cfg
        self._fps_buf: list = []

    def render(
        self,
        frame: np.ndarray,
        *,
        connected:       bool,
        last_shape:      Optional[str],
        status:          str,
        track_result     = None,
        draw_mode:       bool = False,
        detected_shape:  Optional[str] = None,
    ) -> None:
        h, w = frame.shape[:2]
        now  = time.time()

        # FPS counter
        self._fps_buf.append(now)
        self._fps_buf = [t for t in self._fps_buf if now - t < 1.0]
        fps = float(len(self._fps_buf))

        # ── Hand skeleton ─────────────────────────────────────────────────────
        if self.cfg.show_skeleton and track_result and track_result.detected:
            self._draw_skeleton(frame, track_result)

        # ── Draw mode banner ──────────────────────────────────────────────────
        if draw_mode:
            self._draw_mode_hud(frame, w, h)
        else:
            self._draw_idle_hud(frame, w)

        # ── Connection LED ────────────────────────────────────────────────────
        led_color = (0, 220, 60) if connected else (0, 60, 220)
        cv2.circle(frame, (20, 22), 8, led_color, -1, AA)
        cv2.putText(frame, "CONNECTED" if connected else "NO ESP32",
                    (34, 27), FONT_SM, 0.5, led_color, 1, AA)

        # ── Detected shape badge ──────────────────────────────────────────────
        if detected_shape:
            self._draw_detected_badge(frame, detected_shape, w, h)

        # ── Status bar ────────────────────────────────────────────────────────
        self._draw_status(frame, status, h)

        # ── Last shape preview (idle mode only) ───────────────────────────────
        if last_shape and not draw_mode:
            self._draw_shape_preview(frame, last_shape, w, h)

        # ── FPS ───────────────────────────────────────────────────────────────
        if self.cfg.show_fps:
            cv2.putText(frame, f"FPS {fps:.0f}",
                        (w - 90, 27), FONT_SM, 0.6, (180, 180, 180), 1, AA)

        # ── Legend ────────────────────────────────────────────────────────────
        self._draw_legend(frame, w, h, draw_mode)

    # ── Draw mode HUD ─────────────────────────────────────────────────────────

    def _draw_mode_hud(self, frame: np.ndarray, w: int, h: int) -> None:
        # Dim banner background
        overlay = frame.copy()
        cv2.rectangle(overlay, (0, 0), (w, 56), (5, 20, 35), -1)
        cv2.addWeighted(overlay, 0.72, frame, 0.28, 0, frame)

        # Title
        cv2.putText(frame, "DRAW MODE",
                    (w // 2 - 75, 22), FONT, 0.7, (0, 220, 255), 2, AA)

        # Sub-instructions
        steps = [
            ("[point finger]", "draw shape", (0, 200, 200)),
            ("[SPACE]",        "classify & send", (0, 200, 255)),
            ("[C]",            "clear canvas",    (200, 200,   0)),
            ("[D]",            "exit draw mode",  (160, 160, 160)),
        ]
        slot = w // len(steps)
        for i, (key, label, col) in enumerate(steps):
            x = i * slot + 12
            cv2.putText(frame, key,   (x, 40), FONT_SM, 0.42, col, 1, AA)
            cv2.putText(frame, label, (x, 53), FONT_SM, 0.36, col, 1, AA)

    def _draw_idle_hud(self, frame: np.ndarray, w: int) -> None:
        overlay = frame.copy()
        cv2.rectangle(overlay, (w // 2 - 230, 6), (w // 2 + 230, 46), (20, 20, 20), -1)
        cv2.addWeighted(overlay, self.cfg.hud_alpha, frame, 1 - self.cfg.hud_alpha, 0, frame)

        cv2.putText(frame, "[D] DRAW WITH FINGER",
                    (w // 2 - 135, 32), FONT_SM, 0.58, (0, 220, 255), 1, AA)

    # ── Detected shape badge ──────────────────────────────────────────────────

    def _draw_detected_badge(
        self, frame: np.ndarray, shape: str, w: int, h: int
    ) -> None:
        color = SHAPE_COLORS.get(shape, (255, 255, 255))
        label = f"Detected: {shape.upper()}"
        tw    = cv2.getTextSize(label, FONT, 0.8, 2)[0][0]
        x     = w // 2 - tw // 2
        y     = h // 2

        overlay = frame.copy()
        cv2.rectangle(overlay, (x - 16, y - 34), (x + tw + 16, y + 10), (0, 0, 0), -1)
        cv2.addWeighted(overlay, 0.6, frame, 0.4, 0, frame)
        cv2.putText(frame, label, (x, y), FONT, 0.8, color, 2, AA)

    # ── Status bar ────────────────────────────────────────────────────────────

    def _draw_status(self, frame: np.ndarray, status: str, h: int) -> None:
        if "DRAWING" in status:
            color = (0, 220, 80) if "..." not in status else (0, 180, 255)
        elif "Could not" in status or "empty" in status or "failed" in status:
            color = (0, 80, 220)
        elif "DRAW MODE" in status:
            color = (0, 220, 255)
        else:
            color = STATUS_COLORS.get(status, (200, 200, 200))
        cv2.putText(frame, status, (10, h - 16), FONT, 0.65, color, 2, AA)

    # ── Last shape preview ────────────────────────────────────────────────────

    def _draw_shape_preview(
        self, frame: np.ndarray, shape: str, w: int, h: int
    ) -> None:
        cx, cy, r = w - 60, h - 80, 30
        color = SHAPE_COLORS.get(shape, (255, 255, 255))

        overlay = frame.copy()
        cv2.rectangle(overlay, (cx-r-10, cy-r-10), (cx+r+10, cy+r+10), (20, 20, 20), -1)
        cv2.addWeighted(overlay, 0.5, frame, 0.5, 0, frame)

        if shape == "circle":
            cv2.circle(frame, (cx, cy), r, color, 2, AA)
        elif shape == "square":
            pts = np.array([[cx-r,cy-r],[cx+r,cy-r],[cx+r,cy+r],[cx-r,cy+r]])
            cv2.polylines(frame, [pts], True, color, 2, AA)
        elif shape == "triangle":
            pts = np.array([[cx, cy-r],[cx+r, cy+r],[cx-r, cy+r]])
            cv2.polylines(frame, [pts], True, color, 2, AA)

        cv2.putText(frame, shape.upper(), (cx-r, cy+r+14),
                    FONT_SM, 0.38, color, 1, AA)

    # ── Skeleton ──────────────────────────────────────────────────────────────

    def _draw_skeleton(self, frame: np.ndarray, track_result) -> None:
        if not track_result.landmarks:
            return
        h, w = frame.shape[:2]
        lm = track_result.landmarks
        connections = [
            (0,1),(1,2),(2,3),(3,4),
            (0,5),(5,6),(6,7),(7,8),
            (5,9),(9,10),(10,11),(11,12),
            (9,13),(13,14),(14,15),(15,16),
            (13,17),(17,18),(18,19),(19,20),
            (0,17),
        ]
        for a, b in connections:
            x1 = int(lm[a].x * w); y1 = int(lm[a].y * h)
            x2 = int(lm[b].x * w); y2 = int(lm[b].y * h)
            cv2.line(frame, (x1, y1), (x2, y2), (60, 180, 60), 1, AA)
        for i in range(21):
            x = int(lm[i].x * w); y = int(lm[i].y * h)
            cv2.circle(frame, (x, y), 3, (0, 255, 120), -1, AA)

    # ── Legend ────────────────────────────────────────────────────────────────

    def _draw_legend(
        self, frame: np.ndarray, w: int, h: int, draw_mode: bool
    ) -> None:
        lines = (
            ["D=exit draw", "SPACE=send", "C=clear", "H=home", "Q=quit"]
            if draw_mode else
            ["D=draw", "H=home", "Q=quit"]
        )
        for i, txt in enumerate(lines):
            cv2.putText(frame, txt, (w - 120, h - 16 - i * 20),
                        FONT_SM, 0.42, (130, 130, 130), 1, AA)
