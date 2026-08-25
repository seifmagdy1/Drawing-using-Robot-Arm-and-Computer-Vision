"""
src/tracking/hand_tracker.py
=============================
MediaPipe-based real-time hand tracker.

Detects:
  - Index fingertip position (landmark 8)
  - Current hand gesture: "drawing", "fist", "open", "none"

Gesture heuristics
------------------
  drawing  → index finger extended, others curled
  fist     → all fingers curled (MCP > PIP comparison)
  open     → all or most fingers extended
  none     → no hand detected
"""

from __future__ import annotations
import math
from dataclasses import dataclass, field
from typing import Optional, List, Tuple

import cv2
import mediapipe as mp
import numpy as np

from config.settings import Settings


@dataclass
class TrackResult:
    detected:    bool              = False
    index_tip:   Optional[Tuple]   = None      # (x, y) in pixels
    landmarks:   Optional[object]  = None      # raw mediapipe landmark list
    gesture:     str               = "none"    # "drawing" | "fist" | "open" | "none"
    hand_rect:   Optional[Tuple]   = None      # (x1,y1,x2,y2) bounding rect
    wrist_pos:   Optional[Tuple]   = None


class HandTracker:
    """Wraps MediaPipe Hands and exposes per-frame tracking results."""

    # Landmark indices
    WRIST        = 0
    THUMB_TIP    = 4
    INDEX_MCP    = 5;  INDEX_PIP  = 6;  INDEX_DIP  = 7;  INDEX_TIP  = 8
    MIDDLE_MCP   = 9;  MIDDLE_TIP = 12
    RING_MCP     = 13; RING_TIP   = 16
    PINKY_MCP    = 17; PINKY_TIP  = 20

    def __init__(self, cfg: Settings):
        self.cfg = cfg
        self._mp_hands = mp.solutions.hands
        self._mp_draw  = mp.solutions.drawing_utils
        self._mp_style = mp.solutions.drawing_styles

        self.hands = self._mp_hands.Hands(
            static_image_mode       = False,
            max_num_hands           = cfg.mp_max_hands,
            min_detection_confidence= cfg.mp_detection_conf,
            min_tracking_confidence = cfg.mp_tracking_conf,
        )

    # ─────────────────────────────────────────────────────────────────────────
    def process(self, frame: np.ndarray) -> TrackResult:
        """Process a BGR frame and return tracking result."""
        h, w = frame.shape[:2]
        rgb   = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        rgb.flags.writeable = False
        results = self.hands.process(rgb)
        rgb.flags.writeable = True

        if not results.multi_hand_landmarks:
            return TrackResult(detected=False)

        # Take first detected hand
        lm_list  = results.multi_hand_landmarks[0]
        lm       = lm_list.landmark

        # Index fingertip in pixels
        tip_x = int(lm[self.INDEX_TIP].x * w)
        tip_y = int(lm[self.INDEX_TIP].y * h)

        # Wrist
        wx = int(lm[self.WRIST].x * w)
        wy = int(lm[self.WRIST].y * h)

        # Bounding rectangle of hand
        xs = [int(p.x * w) for p in lm]
        ys = [int(p.y * h) for p in lm]
        hand_rect = (min(xs), min(ys), max(xs), max(ys))

        # Draw skeleton on frame (if enabled in cfg)
        if self.cfg.show_skeleton:
            self._mp_draw.draw_landmarks(
                frame,
                lm_list,
                self._mp_hands.HAND_CONNECTIONS,
                self._mp_style.get_default_hand_landmarks_style(),
                self._mp_style.get_default_hand_connections_style(),
            )

        gesture = self._detect_gesture(lm, w, h)

        return TrackResult(
            detected  = True,
            index_tip = (tip_x, tip_y),
            landmarks = lm,
            gesture   = gesture,
            hand_rect = hand_rect,
            wrist_pos = (wx, wy),
        )

    # ─────────────────────────────────────────────────────────────────────────
    def _detect_gesture(self, lm, w: int, h: int) -> str:
        """
        Classify hand pose into one of: drawing | fist | open | none.

        Strategy: compare fingertip y-position to MCP y-position.
        For upward-facing hands: tip.y < MCP.y → extended.
        We use a normalised comparison so it works regardless of hand rotation.
        """
        def tip_above_mcp(tip_id, mcp_id) -> bool:
            """Returns True if finger is extended (tip further from wrist than MCP)."""
            tip = lm[tip_id]
            mcp = lm[mcp_id]
            wrist = lm[self.WRIST]
            # Distance from wrist to tip vs wrist to MCP
            d_tip = math.dist((tip.x, tip.y), (wrist.x, wrist.y))
            d_mcp = math.dist((mcp.x, mcp.y), (wrist.x, wrist.y))
            return d_tip > d_mcp * 1.05   # 5% margin

        index_ext  = tip_above_mcp(self.INDEX_TIP,  self.INDEX_MCP)
        middle_ext = tip_above_mcp(self.MIDDLE_TIP, self.MIDDLE_MCP)
        ring_ext   = tip_above_mcp(self.RING_TIP,   self.RING_MCP)
        pinky_ext  = tip_above_mcp(self.PINKY_TIP,  self.PINKY_MCP)

        n_extended = sum([index_ext, middle_ext, ring_ext, pinky_ext])

        if n_extended == 0:
            return "fist"
        elif n_extended >= 3:
            return "open"
        elif index_ext and not middle_ext and not ring_ext:
            return "drawing"      # pointing / drawing pose
        else:
            return "open"

    # ─────────────────────────────────────────────────────────────────────────
    def release(self):
        self.hands.close()
