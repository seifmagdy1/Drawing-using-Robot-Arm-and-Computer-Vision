"""
src/kinematics/solver.py
========================
2-link planar inverse kinematics for the drawing arm.

Coordinate system (viewed from above, arm draws on a flat surface):

        Y  (forward / reach)
        ^
        |      [drawing area]
        |      centred at (cx, cy)
        |
        O ──────> X  (right)
    (shoulder)

theta1: upper-arm angle from +X axis, CCW positive (degrees)
theta2: forearm angle relative to upper arm, CCW positive (degrees)
        theta2 = 0 → fully extended; theta2 = 180 → fully folded

At the default home position (0, cy_home):
  theta1 ≈ 90°   (arm pointing forward)
  theta2 ≈ 105°  (elbow slightly bent for stability)
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Tuple


@dataclass
class IKResult:
    theta1: float     # shoulder angle (degrees)
    theta2: float     # elbow angle (degrees)
    reachable: bool
    elbow_up: bool


class TwoLinkIKSolver:
    """Planar 2-link IK:  (x, y) → (theta1, theta2) in degrees."""

    def __init__(self, L1: float, L2: float, elbow_up: bool = True):
        self.L1 = L1
        self.L2 = L2
        self.elbow_up = elbow_up
        self.min_reach = abs(L1 - L2)
        self.max_reach = L1 + L2

    def solve(self, x: float, y: float) -> IKResult:
        """Return joint angles for Cartesian target (x, y) in cm."""
        d2 = x * x + y * y
        d  = math.sqrt(d2)

        if d > self.max_reach or d < self.min_reach:
            return IKResult(0.0, 0.0, reachable=False, elbow_up=self.elbow_up)

        cos_t2 = (d2 - self.L1 ** 2 - self.L2 ** 2) / (2.0 * self.L1 * self.L2)
        cos_t2 = max(-1.0, min(1.0, cos_t2))          # clamp for floating-point noise
        theta2_rad = math.acos(cos_t2)
        if not self.elbow_up:
            theta2_rad = -theta2_rad

        k1 = self.L1 + self.L2 * math.cos(theta2_rad)
        k2 = self.L2 * math.sin(theta2_rad)
        theta1_rad = math.atan2(y, x) - math.atan2(k2, k1)

        return IKResult(
            theta1=math.degrees(theta1_rad),
            theta2=math.degrees(theta2_rad),
            reachable=True,
            elbow_up=self.elbow_up,
        )

    def is_reachable(self, x: float, y: float) -> bool:
        d = math.sqrt(x * x + y * y)
        return self.min_reach <= d <= self.max_reach


class ServoMapper:
    """
    Maps IK angles (degrees) to physical servo positions (degrees).

    Uses a home-relative mapping so calibration only requires knowing the
    physical servo angles at the home/ready position:

        servo = home_servo + direction * (ik_angle - ik_angle_at_home)

    direction (+1 or -1) depends on how each servo is physically mounted
    and must be tuned during first-time calibration.
    """

    def __init__(
        self,
        shoulder_home_servo: float,
        elbow_home_servo: float,
        theta1_home: float,
        theta2_home: float,
        shoulder_dir: float,
        elbow_dir: float,
        shoulder_min: float,
        shoulder_max: float,
        elbow_min: float,
        elbow_max: float,
    ):
        self.shoulder_home_servo = shoulder_home_servo
        self.elbow_home_servo    = elbow_home_servo
        self.theta1_home         = theta1_home
        self.theta2_home         = theta2_home
        self.shoulder_dir        = shoulder_dir
        self.elbow_dir           = elbow_dir
        self.shoulder_min        = shoulder_min
        self.shoulder_max        = shoulder_max
        self.elbow_min           = elbow_min
        self.elbow_max           = elbow_max

    @classmethod
    def from_settings(cls, cfg, ik: TwoLinkIKSolver) -> "ServoMapper":
        """Build mapper by solving IK at the home workspace position."""
        home = ik.solve(cfg.workspace_cx, cfg.workspace_cy)
        if not home.reachable:
            raise ValueError(
                f"Home position ({cfg.workspace_cx}, {cfg.workspace_cy}) cm "
                f"is unreachable with L1={ik.L1} L2={ik.L2}. "
                "Adjust workspace_cx / workspace_cy in settings."
            )
        return cls(
            shoulder_home_servo=cfg.shoulder_home_servo,
            elbow_home_servo=cfg.elbow_home_servo,
            theta1_home=home.theta1,
            theta2_home=home.theta2,
            shoulder_dir=cfg.shoulder_servo_dir,
            elbow_dir=cfg.elbow_servo_dir,
            shoulder_min=cfg.shoulder_min,
            shoulder_max=cfg.shoulder_max,
            elbow_min=cfg.elbow_min,
            elbow_max=cfg.elbow_max,
        )

    def _raw_servo_angles(self, theta1: float, theta2: float) -> Tuple[float, float]:
        s = self.shoulder_home_servo + self.shoulder_dir * (theta1 - self.theta1_home)
        e = self.elbow_home_servo    + self.elbow_dir    * (theta2 - self.theta2_home)
        return s, e

    def ik_to_servo(self, theta1: float, theta2: float) -> Tuple[float, float]:
        """Convert IK angles to clamped physical servo angles."""
        s, e = self._raw_servo_angles(theta1, theta2)
        s = max(self.shoulder_min, min(self.shoulder_max, s))
        e = max(self.elbow_min,    min(self.elbow_max,    e))
        return s, e

    def within_limits(self, theta1: float, theta2: float) -> bool:
        """Return True only if the raw (unclamped) servo angles fit within limits."""
        s, e = self._raw_servo_angles(theta1, theta2)
        return (
            self.shoulder_min <= s <= self.shoulder_max
            and self.elbow_min <= e <= self.elbow_max
        )
