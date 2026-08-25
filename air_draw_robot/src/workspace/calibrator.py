"""
src/workspace/calibrator.py
============================
Workspace translation layer.

All shape generators produce points centred at (0, 0).
WorkspaceCalibrator offsets them to (cx, cy) — the drawing area centre in
arm-coordinate centimetres (shoulder joint = origin).

The calibration file (JSON) stores cx, cy, and an optional uniform scale
factor so you can draw shapes at different sizes without touching code.
"""
from __future__ import annotations

import json
import math
import os
from dataclasses import asdict, dataclass
from typing import List, Optional, Tuple

Point = Tuple[float, float]


@dataclass
class WorkspaceConfig:
    cx:    float = 0.0    # drawing-area centre x in arm coords (cm)
    cy:    float = 14.0   # drawing-area centre y in arm coords (cm)
    scale: float = 1.0    # uniform scale applied before translation


class WorkspaceCalibrator:
    """Translates and validates shape coordinates for the robot arm."""

    CALIBRATION_PATH = "config/workspace_calibration.json"

    def __init__(self, config: WorkspaceConfig):
        self.config = config

    # ── Coordinate transform ───────────────────────────────────────────────────

    def to_workspace(self, points: List[Point]) -> List[Point]:
        """Scale then shift shape-local (0,0)-centred points to workspace."""
        s  = self.config.scale
        cx = self.config.cx
        cy = self.config.cy
        return [(x * s + cx, y * s + cy) for x, y in points]

    # ── Reachability check ─────────────────────────────────────────────────────

    def validate(
        self,
        points: List[Point],
        min_r: float,
        max_r: float,
    ) -> Tuple[List[Point], List[int]]:
        """
        Check every point against the reachable annulus [min_r, max_r].
        Returns (valid_points, bad_indices) where bad_indices are out-of-range.
        """
        valid: List[Point] = []
        bad:   List[int]   = []
        for i, (x, y) in enumerate(points):
            r = math.sqrt(x * x + y * y)
            if min_r <= r <= max_r:
                valid.append((x, y))
            else:
                bad.append(i)
        return valid, bad

    # ── Persistence ───────────────────────────────────────────────────────────

    def save(self, path: Optional[str] = None) -> None:
        if path is None:
            path = self.CALIBRATION_PATH
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            json.dump(asdict(self.config), f, indent=2)

    @classmethod
    def load(cls, path: Optional[str] = None) -> "WorkspaceCalibrator":
        if path is None:
            path = cls.CALIBRATION_PATH
        with open(path) as f:
            data = json.load(f)
        return cls(WorkspaceConfig(**data))

    @classmethod
    def from_settings(cls, cfg) -> "WorkspaceCalibrator":
        return cls(WorkspaceConfig(cx=cfg.workspace_cx, cy=cfg.workspace_cy))
