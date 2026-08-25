"""
src/paths/interpolator.py
==========================
Trajectory utilities: densification and pen-event insertion.

densify()        — insert intermediate points so no segment exceeds
                   max_step_cm, giving the ESP32 evenly-spaced angle targets.

build_trajectory() — prepend a pen-up approach move and append a pen-up
                     lift, returning a list of (x, y, pen) tuples ready
                     for IK conversion.
"""
from __future__ import annotations

import math
from typing import List, Tuple

Point    = Tuple[float, float]
Waypoint = Tuple[float, float, int]   # (x, y, pen_down)  pen: 1=down 0=up


def densify(points: List[Point], max_step_cm: float = 0.5) -> List[Point]:
    """
    Resample path so every segment ≤ max_step_cm.
    Keeps motion smooth without flooding the ESP32 step queue.
    """
    if len(points) < 2:
        return list(points)

    result: List[Point] = [points[0]]
    for i in range(1, len(points)):
        p0, p1 = points[i - 1], points[i]
        dist   = math.dist(p0, p1)
        n      = max(1, math.ceil(dist / max_step_cm))
        x0, y0 = p0
        x1, y1 = p1
        for k in range(1, n + 1):
            t = k / n
            result.append((x0 + t * (x1 - x0), y0 + t * (y1 - y0)))
    return result


def build_trajectory(draw_points: List[Point]) -> List[Waypoint]:
    """
    Wrap a sequence of draw points with pen-up/down transitions.

    Returns:
        [(x, y, 0),   ← move to start with pen up
         (x, y, 1),   ← draw all shape points
         ...
         (x, y, 0)]   ← lift pen at end
    """
    if not draw_points:
        return []

    x0, y0   = draw_points[0]
    xn, yn   = draw_points[-1]
    wpts: List[Waypoint] = [(x0, y0, 0)]
    for x, y in draw_points:
        wpts.append((x, y, 1))
    wpts.append((xn, yn, 0))
    return wpts
