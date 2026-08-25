"""
src/kinematics/ik_engine.py
============================
Self-contained 2-link planar IK + path generation for a drawing robot.

  No ML.  No classification.  No heavy smoothing.  Deterministic only.

Coordinate system (shoulder joint = origin, viewed from above):

        Y  (forward / reach direction)
        ^
        |
        O ──────> X  (right)
    (shoulder)

Link lengths:
    L1 = shoulder → elbow    (default 12 cm)
    L2 = elbow    → pen tip  (default 12 cm)

Quick-start
-----------
    from src.kinematics.ik_engine import square, translate_and_scale, build_trajectory

    pts  = square(6.0)                         # 6 cm square around origin
    pts  = translate_and_scale(pts, 0.0, 14.0) # place 14 cm forward
    traj = build_trajectory(pts, debug=True)   # [(θ1, θ2, pen), ...]
"""

from __future__ import annotations

import math
from typing import List, Optional, Tuple

# ── Public types ───────────────────────────────────────────────────────────────
Point    = Tuple[float, float]
Waypoint = Tuple[float, float, int]   # (theta1_deg, theta2_deg, pen_state)


# ══════════════════════════════════════════════════════════════════════════════
# 1.  INVERSE KINEMATICS
# ══════════════════════════════════════════════════════════════════════════════

def solve_ik(
    x: float,
    y: float,
    L1: float = 12.0,
    L2: float = 12.0,
    elbow_up: bool = True,
) -> Optional[Tuple[float, float]]:
    """
    2-link planar IK via the law of cosines.

    Parameters
    ----------
    x, y      : target position in cm (shoulder = origin)
    L1        : upper-arm length in cm
    L2        : forearm length in cm
    elbow_up  : True  → θ2 > 0  (elbow above the line shoulder–target)
                False → θ2 < 0  (elbow below)

    Returns
    -------
    (theta1_deg, theta2_deg) on success, None if the point is unreachable.

    Formulas
    --------
        d       = sqrt(x² + y²)
        θ2      = ±acos( (x²+y² − L1²−L2²) / (2·L1·L2) )
        θ1      = atan2(y, x) − atan2(L2·sin θ2,  L1 + L2·cos θ2)
    """
    d2 = x * x + y * y
    d  = math.sqrt(d2)

    max_reach = L1 + L2
    min_reach = abs(L1 - L2)

    if d > max_reach or d < min_reach:
        return None                        # outside reachable annulus

    # ── Elbow angle (law of cosines) ──────────────────────────────────────────
    cos_t2 = (d2 - L1 * L1 - L2 * L2) / (2.0 * L1 * L2)
    cos_t2 = max(-1.0, min(1.0, cos_t2))  # clamp: guards against float noise
    theta2  = math.acos(cos_t2)           # always in [0, π]
    if not elbow_up:
        theta2 = -theta2

    # ── Shoulder angle ────────────────────────────────────────────────────────
    k1     = L1 + L2 * math.cos(theta2)
    k2     = L2 * math.sin(theta2)
    theta1 = math.atan2(y, x) - math.atan2(k2, k1)

    return (math.degrees(theta1), math.degrees(theta2))


# ══════════════════════════════════════════════════════════════════════════════
# 2.  PATH GENERATORS  — deterministic, uniform spacing, closed, no randomness
# ══════════════════════════════════════════════════════════════════════════════

def square(size_cm: float, n_per_side: int = 20) -> List[Point]:
    """
    Closed square centred at (0, 0), traversed CCW from the bottom-left corner.

    Returns 4 · n_per_side + 1 points (last point = first point, shape closed).
    Corner coordinates are always included exactly — no rounding at vertices.

    Parameters
    ----------
    size_cm    : side length (cm)
    n_per_side : interpolated waypoints per side (spacing = size_cm / n_per_side)
    """
    h = size_cm / 2.0
    corners: List[Point] = [
        (-h, -h),   # ① bottom-left  ← anchor / start
        ( h, -h),   # ② bottom-right
        ( h,  h),   # ③ top-right
        (-h,  h),   # ④ top-left
        (-h, -h),   # ① close (exact copy of start)
    ]
    return _interpolate_polygon(corners, n_per_side)


def circle(radius_cm: float, n_steps: int = 72) -> List[Point]:
    """
    Closed circle centred at (0, 0), traversed CCW from the rightmost point.

    Returns n_steps + 1 points (last point = first point, shape closed).
    Angular spacing is uniform: Δangle = 2π / n_steps.

    Parameters
    ----------
    radius_cm : circle radius (cm)
    n_steps   : total waypoints around the circumference
                72 → one point every 5° ≈ 0.52 cm arc for r = 6 cm
    """
    pts: List[Point] = []
    for i in range(n_steps + 1):
        a = 2.0 * math.pi * i / n_steps
        pts.append((radius_cm * math.cos(a), radius_cm * math.sin(a)))
    return pts


def triangle(size_cm: float, n_per_side: int = 20) -> List[Point]:
    """
    Closed equilateral triangle centred at (0, 0), apex pointing up.

    Returns 3 · n_per_side + 1 points (last point = first point, shape closed).
    Exactly 3 distinct vertex coordinates; each side is linearly interpolated.

    Parameters
    ----------
    size_cm    : side length (cm)
    n_per_side : interpolated waypoints per side
    """
    h = size_cm * math.sqrt(3.0) / 2.0
    corners: List[Point] = [
        ( 0.0,              2.0 * h / 3.0),   # ① apex  ← anchor / start
        ( size_cm / 2.0,   -h / 3.0),         # ② bottom-right
        (-size_cm / 2.0,   -h / 3.0),         # ③ bottom-left
        ( 0.0,              2.0 * h / 3.0),   # ① close
    ]
    return _interpolate_polygon(corners, n_per_side)


def _interpolate_polygon(corners: List[Point], n_per_side: int) -> List[Point]:
    """
    Walk each polygon segment with n_per_side evenly-spaced points.
    The first point of each segment is included; the last point of the final
    segment is appended to close the shape.
    """
    pts: List[Point] = []
    for i in range(len(corners) - 1):
        x0, y0 = corners[i]
        x1, y1 = corners[i + 1]
        for j in range(n_per_side):
            t = j / n_per_side
            pts.append((x0 + t * (x1 - x0), y0 + t * (y1 - y0)))
    pts.append(corners[-1])   # exact closing point
    return pts


# ══════════════════════════════════════════════════════════════════════════════
# 3.  WORKSPACE NORMALISATION
# ══════════════════════════════════════════════════════════════════════════════

def translate_and_scale(
    points: List[Point],
    cx: float,
    cy: float,
    scale: float = 1.0,
) -> List[Point]:
    """
    Scale uniformly then translate the shape centre to (cx, cy).

    All generators produce shapes centred at (0, 0).  Call this to place
    them in the robot's physical drawing workspace.

    Parameters
    ----------
    cx, cy : target centre in arm coordinates (cm, shoulder = origin)
    scale  : uniform size multiplier (1.0 = no change)

    Example
    -------
        pts = square(6.0)                       # unit shape at origin
        pts = translate_and_scale(pts, 0, 14)   # place 14 cm ahead
    """
    return [(x * scale + cx, y * scale + cy) for x, y in points]


# ══════════════════════════════════════════════════════════════════════════════
# 4.  TRAJECTORY SMOOTHING  — linear interpolation only, corners preserved
# ══════════════════════════════════════════════════════════════════════════════

def densify(points: List[Point], max_step_cm: float = 0.5) -> List[Point]:
    """
    Insert intermediate waypoints so no segment exceeds max_step_cm.

    Only pure linear interpolation is used — no Gaussian, no spline, no
    Bézier.  This guarantees that corner coordinates are never modified.

    Parameters
    ----------
    max_step_cm : maximum allowed distance between consecutive points (cm)
                  Recommended range: 0.3 – 0.5 cm
    """
    if len(points) < 2:
        return list(points)

    result: List[Point] = [points[0]]
    for i in range(1, len(points)):
        x0, y0 = points[i - 1]
        x1, y1 = points[i]
        dist = math.dist((x0, y0), (x1, y1))
        n    = max(1, math.ceil(dist / max_step_cm))
        for k in range(1, n + 1):
            t = k / n
            result.append((x0 + t * (x1 - x0), y0 + t * (y1 - y0)))
    return result


# ══════════════════════════════════════════════════════════════════════════════
# 5.  FULL PIPELINE  — shape points → servo trajectory
# ══════════════════════════════════════════════════════════════════════════════

def build_trajectory(
    shape_points:  List[Point],
    L1:            float = 12.0,
    L2:            float = 12.0,
    elbow_up:      bool  = True,
    max_step_cm:   float = 0.5,
    debug:         bool  = True,
) -> List[Waypoint]:
    """
    Convert (x, y) shape points to a servo trajectory.

    Pipeline
    --------
    1. Densify  — ensure max spacing ≤ max_step_cm
    2. IK solve — (x, y) → (θ1, θ2) or skip if unreachable
    3. Pen wrap — prepend pen-up travel; set pen-down for all draw points;
                  append pen-up lift at end

    Output format
    -------------
    List of (theta1_deg, theta2_deg, pen_state):
        pen_state = 1 → pen down (drawing)
        pen_state = 0 → pen up   (travel / lift)

    Structure:
        [(t1, t2, 0),          ← pen up:  move to start position
         (t1, t2, 1), ...      ← pen down: draw all shape points
         (t1, t2, 0)]          ← pen up:  lift at end

    Debug output (when debug=True)
    -------------------------------
        x, y → θ1, θ2        (per point)
        unreachable count
        max radius reached
    """
    if debug:
        print(f"\n{'─'*60}")
        print(f"  build_trajectory  |  L1={L1} cm  L2={L2} cm")
        print(f"  max_step_cm={max_step_cm}  |  input points: {len(shape_points)}")
        print(f"{'─'*60}")

    # Step 1: densify
    pts = densify(shape_points, max_step_cm)
    if debug:
        print(f"  After densify: {len(pts)} points\n")

    # Step 2: IK solve
    solved:             List[Tuple[float, float]] = []
    unreachable_count:  int   = 0
    max_radius:         float = 0.0

    for x, y in pts:
        r = math.sqrt(x * x + y * y)
        if r > max_radius:
            max_radius = r

        angles = solve_ik(x, y, L1, L2, elbow_up)

        if angles is None:
            unreachable_count += 1
            if debug:
                print(f"  [SKIP]  ({x:7.3f}, {y:7.3f})  d={r:.3f} cm  "
                      f"UNREACHABLE  (arm reach = {L1+L2:.1f} cm)")
        else:
            t1, t2 = angles
            if debug:
                print(f"  ({x:7.3f}, {y:7.3f})  →  θ1={t1:8.3f}°  θ2={t2:8.3f}°")
            solved.append((t1, t2))

    # Debug summary
    if debug:
        print(f"\n{'─'*60}")
        print(f"  Input points      : {len(shape_points)}")
        print(f"  After densify     : {len(pts)}")
        print(f"  Successfully solved: {len(solved)}")
        print(f"  Unreachable skipped: {unreachable_count}")
        print(f"  Max radius reached : {max_radius:.3f} cm  "
              f"(arm reach = {L1+L2:.1f} cm,  min = {abs(L1-L2):.1f} cm)")
        print(f"{'─'*60}\n")

    if not solved:
        return []

    # Step 3: wrap with pen events
    trajectory: List[Waypoint] = []
    trajectory.append((*solved[0],  0))       # pen up  — approach
    for t1, t2 in solved:
        trajectory.append((t1, t2, 1))        # pen down — draw
    trajectory.append((*solved[-1], 0))       # pen up  — lift

    return trajectory


# ══════════════════════════════════════════════════════════════════════════════
# 6.  VISUALISATION  (requires matplotlib — optional)
# ══════════════════════════════════════════════════════════════════════════════

def visualize(
    shape_points: List[Point],
    trajectory:   List[Waypoint],
    L1:           float = 12.0,
    L2:           float = 12.0,
    title:        str   = "IK Engine",
) -> None:
    """
    Three-panel matplotlib plot:
      ① Original XY shape + workspace reachability ring
      ② IK-reconstructed path (forward kinematics verify)
      ③ Joint angle profiles (θ1, θ2 vs waypoint index)

    Requires: pip install matplotlib
    """
    try:
        import matplotlib.pyplot as plt
    except ImportError:
        print("[visualize] matplotlib not installed — skipping.  pip install matplotlib")
        return

    # ── Pre-compute ───────────────────────────────────────────────────────────
    angles     = [(t1, t2) for t1, t2, pen in trajectory if pen == 1]
    draw_pts_x = [L1*math.cos(math.radians(t1)) + L2*math.cos(math.radians(t1+t2))
                  for t1, t2 in angles]
    draw_pts_y = [L1*math.sin(math.radians(t1)) + L2*math.sin(math.radians(t1+t2))
                  for t1, t2 in angles]

    outer_r = L1 + L2
    inner_r = abs(L1 - L2)
    outer_x, outer_y, inner_x, inner_y = [], [], [], []
    for i in range(361):
        t     = 2.0 * math.pi * i / 360
        cos_t = math.cos(t)
        sin_t = math.sin(t)
        outer_x.append(outer_r * cos_t); outer_y.append(outer_r * sin_t)
        inner_x.append(inner_r * cos_t); inner_y.append(inner_r * sin_t)

    shape_x = [p[0] for p in shape_points]
    shape_y = [p[1] for p in shape_points]

    fig, axes = plt.subplots(1, 3, figsize=(17, 5))
    fig.suptitle(f"AirDraw Robot — {title}", fontsize=12, fontweight="bold")

    # ── Panel 1: shape + workspace ────────────────────────────────────────────
    ax = axes[0]
    ax.set_title("Shape Path + Workspace", fontsize=10)
    ax.set_aspect("equal")
    ax.grid(True, alpha=0.25)

    ax.fill(outer_x, outer_y, color="#d0f0c0", alpha=0.5, label="Reachable")
    ax.fill(inner_x, inner_y, color="white",   alpha=1.0)
    ax.plot(outer_x, outer_y, "g--", lw=0.9, alpha=0.6)
    ax.plot(inner_x, inner_y, "r--", lw=0.9, alpha=0.6)

    ax.plot(shape_x + [shape_x[0]], shape_y + [shape_y[0]],
            "b-", lw=2.0, label="Shape")
    ax.scatter(shape_x[0], shape_y[0], c="blue", s=100, zorder=6, label="Start")
    ax.plot(0, 0, "k+", ms=14, mew=2.5, label="Shoulder")

    ax.set_xlabel("X (cm)");  ax.set_ylabel("Y (cm)")
    ax.legend(fontsize=7, loc="upper right")

    # ── Panel 2: IK-reconstructed path ───────────────────────────────────────
    ax2 = axes[1]
    ax2.set_title("IK Reconstructed (FK verify)", fontsize=10)
    ax2.set_aspect("equal")
    ax2.grid(True, alpha=0.25)

    ax2.plot(shape_x + [shape_x[0]], shape_y + [shape_y[0]],
             "b--", lw=1.2, alpha=0.4, label="Original")
    if draw_pts_x:
        ax2.plot(draw_pts_x + [draw_pts_x[0]], draw_pts_y + [draw_pts_y[0]],
                 "m-", lw=2.0, label="IK path")
        ax2.scatter(draw_pts_x[0], draw_pts_y[0], c="purple", s=100, zorder=6)

    ax2.plot(0, 0, "k+", ms=14, mew=2.5)
    ax2.set_xlabel("X (cm)");  ax2.set_ylabel("Y (cm)")
    ax2.legend(fontsize=7, loc="upper right")

    # ── Panel 3: joint angle profiles ─────────────────────────────────────────
    ax3 = axes[2]
    ax3.set_title("Joint Angle Profiles", fontsize=10)
    ax3.grid(True, alpha=0.25)

    all_t1, all_t2 = map(list, zip(*((t1, t2) for t1, t2, _ in trajectory)))
    idx    = range(len(trajectory))

    ax3.plot(idx, all_t1, "b-",  lw=1.5, label="θ1 (shoulder)")
    ax3.plot(idx, all_t2, "r-",  lw=1.5, label="θ2 (elbow)")

    # Mark pen transitions
    for i, (_, _, pen) in enumerate(trajectory):
        if i > 0 and trajectory[i-1][2] != pen:
            ax3.axvline(x=i, color="gray", lw=0.8, linestyle=":")

    ax3.set_xlabel("Waypoint index");  ax3.set_ylabel("Angle (degrees)")
    ax3.legend(fontsize=7, loc="upper right")

    plt.tight_layout()
    plt.show()


# ══════════════════════════════════════════════════════════════════════════════
# 7.  DEMO  — run this file directly to test all shapes
# ══════════════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    # Arm parameters
    L1, L2 = 12.0, 12.0
    CENTRE  = (0.0, 16.0)   # drawing area centre: 16 cm straight ahead

    # ── Square ────────────────────────────────────────────────────────────────
    print("=" * 60)
    print("SQUARE  (side=6 cm)")
    print("=" * 60)
    sq_pts  = square(6.0, n_per_side=20)
    sq_pts  = translate_and_scale(sq_pts, *CENTRE)
    sq_traj = build_trajectory(sq_pts, L1, L2, max_step_cm=0.5, debug=True)
    print(f"  → {len(sq_traj)} trajectory waypoints")

    # ── Circle ────────────────────────────────────────────────────────────────
    print("=" * 60)
    print("CIRCLE  (radius=3 cm)")
    print("=" * 60)
    ci_pts  = circle(3.0, n_steps=72)
    ci_pts  = translate_and_scale(ci_pts, *CENTRE)
    ci_traj = build_trajectory(ci_pts, L1, L2, max_step_cm=0.5, debug=True)
    print(f"  → {len(ci_traj)} trajectory waypoints")

    # ── Triangle ─────────────────────────────────────────────────────────────
    print("=" * 60)
    print("TRIANGLE  (side=6 cm)")
    print("=" * 60)
    tr_pts  = triangle(6.0, n_per_side=20)
    tr_pts  = translate_and_scale(tr_pts, *CENTRE)
    tr_traj = build_trajectory(tr_pts, L1, L2, max_step_cm=0.5, debug=True)
    print(f"  → {len(tr_traj)} trajectory waypoints")

    # ── Visualise ─────────────────────────────────────────────────────────────
    print("\nLaunching matplotlib visualisations …")
    visualize(sq_pts, sq_traj, L1, L2, title="Square")
    visualize(ci_pts, ci_traj, L1, L2, title="Circle")
    visualize(tr_pts, tr_traj, L1, L2, title="Triangle")
