"""
src/utils/smoother.py
======================
Two-stage trajectory smoothing:

  Stage 1 — Exponential moving average (fast, causal)
  Stage 2 — Kalman filter (optimal state estimation, reduces jitter)

Both can be toggled via config.  The Kalman filter models the fingertip as a
2D point with constant-velocity dynamics.
"""

from __future__ import annotations
from typing import List, Tuple, Optional
from collections import deque

import numpy as np
import cv2

from config.settings import Settings


class KalmanFilter2D:
    """
    Simple 2D Kalman filter for (x, y) position tracking.
    State vector: [x, y, vx, vy]
    """

    def __init__(self, process_noise: float = 1e-2, measurement_noise: float = 1e-1):
        self.kf = cv2.KalmanFilter(4, 2)
        self.kf.measurementMatrix = np.array(
            [[1, 0, 0, 0],
             [0, 1, 0, 0]], dtype=np.float32
        )
        dt = 1.0
        self.kf.transitionMatrix = np.array(
            [[1, 0, dt, 0],
             [0, 1,  0, dt],
             [0, 0,  1, 0],
             [0, 0,  0, 1]], dtype=np.float32
        )
        self.kf.processNoiseCov  = np.eye(4, dtype=np.float32) * process_noise
        self.kf.measurementNoiseCov = np.eye(2, dtype=np.float32) * measurement_noise
        self.kf.errorCovPost = np.eye(4, dtype=np.float32)
        self._initialised = False

    def update(self, x: float, y: float) -> Tuple[float, float]:
        measurement = np.array([[x], [y]], dtype=np.float32)
        if not self._initialised:
            self.kf.statePost = np.array([[x], [y], [0], [0]], dtype=np.float32)
            self._initialised = True
        self.kf.predict()
        estimated = self.kf.correct(measurement)
        return float(estimated[0]), float(estimated[1])

    def reset(self):
        self._initialised = False
        self.kf.errorCovPost = np.eye(4, dtype=np.float32)


class TrajectorySmoother:
    """
    Applies moving-average + optional Kalman filter to the drawing trajectory.
    Also sub-samples dense trajectories for faster classification.
    """

    def __init__(self, cfg: Settings):
        self.window         = cfg.smoother_window
        self.kalman_enabled = cfg.kalman_enabled
        self.max_len        = cfg.max_trajectory_len
        self._kalman        = KalmanFilter2D()
        self._ema_buf: deque = deque(maxlen=self.window)

    # ── Real-time smooth (called per-frame for live preview) ──────────────────
    def smooth_point(self, pt: Tuple[float, float]) -> Tuple[float, float]:
        """Smooth a single incoming point and return the filtered position."""
        self._ema_buf.append(pt)
        # Moving average
        xs = [p[0] for p in self._ema_buf]
        ys = [p[1] for p in self._ema_buf]
        mx, my = sum(xs) / len(xs), sum(ys) / len(ys)
        # Kalman
        if self.kalman_enabled:
            mx, my = self._kalman.update(mx, my)
        return mx, my

    # ── Batch smooth (called on full trajectory before classification) ─────────
    def get_smoothed(self, raw_points: List[Tuple]) -> List[Tuple[float, float]]:
        """
        Return a smoothed + sub-sampled version of the full trajectory.
        Suitable for feeding directly into the shape classifier.
        """
        if len(raw_points) < 2:
            return list(raw_points)

        pts = np.array(raw_points, dtype=np.float32)

        # Gaussian smoothing kernel on x and y separately
        k = min(self.window | 1, len(pts))   # must be odd
        if k >= 3:
            from scipy.ndimage import gaussian_filter1d
            try:
                sigma = k / 3.0
                pts[:, 0] = gaussian_filter1d(pts[:, 0], sigma=sigma)
                pts[:, 1] = gaussian_filter1d(pts[:, 1], sigma=sigma)
            except ImportError:
                # Fallback: simple moving average if scipy not available
                for i in range(k // 2, len(pts) - k // 2):
                    pts[i] = pts[i - k // 2: i + k // 2 + 1].mean(axis=0)

        # Sub-sample to at most max_len points (uniform)
        if len(pts) > self.max_len:
            idx = np.linspace(0, len(pts) - 1, self.max_len, dtype=int)
            pts = pts[idx]

        return [(float(p[0]), float(p[1])) for p in pts]

    def reset(self):
        self._kalman.reset()
        self._ema_buf.clear()
