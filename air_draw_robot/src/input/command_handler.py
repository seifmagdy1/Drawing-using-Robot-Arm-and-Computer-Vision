"""
src/input/command_handler.py
=============================
Decodes keyboard keys and optional hand gestures into shape commands.

Keyboard (direct trigger — instant):
    1 or S  → "square"
    2 or C  → "circle"
    3 or T  → "triangle"
    H       → "home"

Gesture (hold for threshold frames to trigger):
    1 finger  (drawing gesture)  → "square"
    all open  (open gesture)     → "circle"
    fist held                    → "triangle"

Gesture mode is off by default; toggle with G key in main.py.
"""
from __future__ import annotations

from typing import Optional

# Key → shape map
_KEY_MAP = {
    ord("1"): "square",
    ord("s"): "square",
    ord("2"): "circle",
    ord("c"): "circle",
    ord("3"): "triangle",
    ord("t"): "triangle",
    ord("h"): "home",
}

# Gesture name → shape
_GESTURE_MAP = {
    "drawing": "square",    # index extended
    "open":    "circle",    # all fingers open
    "fist":    "triangle",  # closed fist
}


class CommandHandler:
    """Translates raw input events into shape command strings."""

    def __init__(self, gesture_enabled: bool = False, hold_frames: int = 30):
        self.gesture_enabled = gesture_enabled
        self._hold_frames    = hold_frames
        self._cur_gesture:   Optional[str] = None
        self._hold_count:    int = 0

    # ── Keyboard ──────────────────────────────────────────────────────────────

    def handle_key(self, key: int) -> Optional[str]:
        """Return command string for key code, or None."""
        return _KEY_MAP.get(key)

    # ── Gesture ───────────────────────────────────────────────────────────────

    def handle_gesture(self, track_result) -> Optional[str]:
        """
        Return a shape command once the same gesture has been held for
        hold_frames consecutive frames, or None otherwise.
        track_result is a HandTracker.TrackResult (duck-typed, no hard import).
        """
        if not self.gesture_enabled:
            return None
        if not track_result or not track_result.detected:
            self._reset_gesture()
            return None

        gesture = track_result.gesture
        cmd     = _GESTURE_MAP.get(gesture)
        if cmd is None:
            self._reset_gesture()
            return None

        if gesture == self._cur_gesture:
            self._hold_count += 1
        else:
            self._cur_gesture = gesture
            self._hold_count  = 1

        if self._hold_count == self._hold_frames:
            self._reset_gesture()
            return cmd

        return None

    def _reset_gesture(self) -> None:
        self._cur_gesture = None
        self._hold_count  = 0
