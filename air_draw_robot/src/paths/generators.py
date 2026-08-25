"""
src/paths/generators.py
========================
Deterministic parametric path generators.

All shapes are centred at (cx, cy) and returned as a closed list of (x, y)
points in arm-workspace centimetres.  The WorkspaceCalibrator translates
these to the robot's coordinate frame before IK is applied.

Point spacing is uniform along each segment so IK-computed servo angles
change smoothly, avoiding jerky motion at corners.
"""
from __future__ import annotations

import math
from typing import List, Tuple

Point = Tuple[float, float]


def square(side_cm: float, cx: float, cy: float, n_per_side: int = 20) -> List[Point]:
    """
    Closed square centred at (cx, cy), traversed counter-clockwise from
    the bottom-left corner.  Returns 4*n_per_side + 1 points (last = first).
    """
    h = side_cm / 2.0
    corners: List[Point] = [
        (cx - h, cy - h),   # bottom-left
        (cx + h, cy - h),   # bottom-right
        (cx + h, cy + h),   # top-right
        (cx - h, cy + h),   # top-left
        (cx - h, cy - h),   # back to start (closes the square)
    ]
    return _walk_polygon(corners, n_per_side)


def circle(radius_cm: float, cx: float, cy: float, n_steps: int = 36) -> List[Point]:
    """
    Closed circle centred at (cx, cy), traversed counter-clockwise from
    the rightmost point.  Returns n_steps + 1 points (last = first).
    """
    pts: List[Point] = []
    for i in range(n_steps + 1):
        angle = 2.0 * math.pi * i / n_steps
        pts.append((cx + radius_cm * math.cos(angle),
                    cy + radius_cm * math.sin(angle)))
    return pts


def triangle(side_cm: float, cx: float, cy: float, n_per_side: int = 20) -> List[Point]:
    """
    Closed equilateral triangle centred at (cx, cy), apex pointing up.
    Traversed counter-clockwise from the apex.
    Returns 3*n_per_side + 1 points (last = first).
    """
    h = side_cm * math.sqrt(3.0) / 2.0
    corners: List[Point] = [
        (cx,                    cy + 2.0 * h / 3.0),   # apex
        (cx + side_cm / 2.0,   cy - h / 3.0),          # bottom-right
        (cx - side_cm / 2.0,   cy - h / 3.0),          # bottom-left
        (cx,                    cy + 2.0 * h / 3.0),   # close
    ]
    return _walk_polygon(corners, n_per_side)


# ── Internal helper ────────────────────────────────────────────────────────────

def _walk_polygon(corners: List[Point], n_per_side: int) -> List[Point]:
    """Linearly interpolate n_per_side points along each polygon segment."""
    pts: List[Point] = []
    for i in range(len(corners) - 1):
        x0, y0 = corners[i]
        x1, y1 = corners[i + 1]
        for j in range(n_per_side):
            t = j / n_per_side
            pts.append((x0 + t * (x1 - x0), y0 + t * (y1 - y0)))
    pts.append(corners[-1])   # include the closing point exactly
    return pts
