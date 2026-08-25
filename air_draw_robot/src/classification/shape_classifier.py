"""
src/classification/shape_classifier.py
=======================================
Improved multi-stage shape classifier pipeline for real-time air drawing.

Stage 0  Trajectory preprocessing  (resample to 64 pts + Gaussian smooth)
Stage 1  Contour analysis           (cv2.approxPolyDP, circularity, hull defects)
Stage 2  Feature extraction         (16-element vector, contour-driven)
Stage 3  Rule-based classifier      (polygon-corner-count driven)
Stage 4  ML classifier              (KNN + SVM ensemble, z-score normalised)

Shapes supported: square | circle | triangle

WHY the old approach failed
---------------------------
* _count_corners() scanned raw trajectory angle changes — MediaPipe jitter
  produced wildly different counts for the same shape on each run.
* RDP simplification on the raw noisy trajectory was unstable; a slow drawing
  has more points than a fast one, so edge_count varied with drawing speed.
* circle detection relied on radius_variance alone, which confused ellipses.
* only 3 shapes supported: square, circle, triangle.

HOW the new pipeline works
--------------------------
1. Resample: 64 evenly-spaced points along arc length → drawing speed is
   irrelevant; the same shape always produces the same point density.
2. Smooth: Gaussian σ=1.5 kills MediaPipe jitter without smearing corners.
3. Rasterise: draw thick polyline on 256×256 image + morphological close →
   robust filled contour even when drawing start/end don't meet perfectly.
4. approxPolyDP: Douglas-Peucker on the rasterised contour (ε = 2% of
   perimeter) gives a stable polygon vertex count:
     circle → 8-20+ corners (smooth curve = many segments)
     square → ~4 corners
     triangle → ~3 corners
5. Circularity = 4πA/P²: 1.0 for a perfect circle, drops sharply for any
   polygon. Robust single discriminator for circle vs everything else.
6. Convex-hull defects: depth of concavities in the hull — computed but
   used only as a penalty to prevent false positives on irregular blobs.
7. Interior angle variance: a square has 4 angles all near 90° → near-zero
   variance; a triangle has 60°-90° spread → higher variance. Stable.
"""

from __future__ import annotations
import math
import pickle
import logging
from pathlib import Path
from typing import List, Tuple, Dict, Optional

import numpy as np
import cv2

from config.settings import Settings

log = logging.getLogger(__name__)

SHAPES    = ["square", "circle", "triangle"]
MODEL_PATH = Path("assets/classifier_model.pkl")


# ─────────────────────────────────────────────────────────────────────────────
# Stage 0 — Trajectory Preprocessor
# ─────────────────────────────────────────────────────────────────────────────

class TrajectoryPreprocessor:
    """
    Resample and denoise the raw finger trajectory before any analysis.

    Resampling to a fixed N points makes classification drawing-speed
    invariant: a fast circle and a slow circle produce the same feature
    vector. Gaussian smoothing removes sub-pixel MediaPipe jitter that
    would otherwise create ghost corners in approxPolyDP.
    """

    RESAMPLE_N = 64

    def process(self, points: List[Tuple[float, float]]) -> Optional[np.ndarray]:
        """Return cleaned (N, 2) float32 array, or None if too few points."""
        if len(points) < 10:
            return None
        pts = np.array(points, dtype=np.float64)

        # Drop stationary duplicates (hand held still between frames)
        dists = np.linalg.norm(np.diff(pts, axis=0), axis=1)
        keep  = np.concatenate([[True], dists > 0.5])
        pts   = pts[keep]
        if len(pts) < 5:
            return None

        pts = self._resample_by_arc(pts, self.RESAMPLE_N)
        # WHY σ=0.8 not 1.5: with 64 points, each square side spans ~16 pts.
        # A 90° corner spans only 2-3 pts. σ=1.5 (radius≈4.5 pts) erases corners
        # before approxPolyDP sees them. σ=0.8 (radius≈2.4 pts) kills jitter
        # but leaves the angular structure intact.
        pts = self._smooth_gaussian(pts, sigma=0.8)
        return pts.astype(np.float32)

    def _resample_by_arc(self, pts: np.ndarray, n: int) -> np.ndarray:
        """Resample to n evenly-spaced points along cumulative arc length."""
        segs  = np.linalg.norm(np.diff(pts, axis=0), axis=1)
        arc   = np.concatenate([[0.0], np.cumsum(segs)])
        total = arc[-1]
        if total < 1e-6:
            return pts
        targets = np.linspace(0.0, total, n)
        new_pts = np.zeros((n, 2))
        for i, t in enumerate(targets):
            idx = int(np.searchsorted(arc, t))
            if idx == 0:
                new_pts[i] = pts[0]
            elif idx >= len(pts):
                new_pts[i] = pts[-1]
            else:
                alpha     = (t - arc[idx - 1]) / max(arc[idx] - arc[idx - 1], 1e-9)
                new_pts[i] = pts[idx - 1] * (1 - alpha) + pts[idx] * alpha
        return new_pts

    def _smooth_gaussian(self, pts: np.ndarray, sigma: float = 1.5) -> np.ndarray:
        try:
            from scipy.ndimage import gaussian_filter1d
            pts[:, 0] = gaussian_filter1d(pts[:, 0], sigma=sigma)
            pts[:, 1] = gaussian_filter1d(pts[:, 1], sigma=sigma)
        except ImportError:
            k = 5
            for i in range(k // 2, len(pts) - k // 2):
                pts[i] = pts[i - k // 2: i + k // 2 + 1].mean(axis=0)
        return pts


# ─────────────────────────────────────────────────────────────────────────────
# Stage 1 — Contour Analyzer
# ─────────────────────────────────────────────────────────────────────────────

class ContourAnalyzer:
    """
    Rasterise the trajectory and run OpenCV contour analysis.

    Rasterising first (thick polyline + morphological close) gives a robust
    closed contour even when the user's start and end points don't overlap.
    cv2.approxPolyDP on the contour is far more stable than angle-scanning
    the raw noisy point sequence because:
      a) morphological operations fill jitter-caused gaps
      b) ε is perimeter-relative so scale changes don't break it
      c) Douglas-Peucker is numerically robust and well-tested in OpenCV
    """

    IMG_SIZE = 256
    MARGIN   = 20

    def analyze(self, pts: np.ndarray) -> Dict:
        result: Dict = {
            "traj_corners":     0,     # fine corners ε=4%
            "coarse_corners":   0,     # single ε=8% (kept for reference)
            "robust_corners":   0,     # median across ε=4-10% — USE THIS
            "mean_turn_angle":  90.0,  # mean exterior corner angle in degrees
            "seg_curviness":    0.0,   # arc/chord ratio per segment
            "poly_corners":     0,     # corners from rasterized contour (secondary)
            "circularity":      0.0,
            "solidity":         1.0,
            "convexity":        1.0,
            "hull_defect_depth":0.0,
            "angle_variance":   0.0,
            "contour_area":     0.0,
            "hull_area":        0.0,
            "perimeter":        0.0,
            "is_closed":        False,
            "approx_pts":       None,
            "_mn":    None,
            "_scale": 1.0,
        }

        img, scale, mn = self._render_trajectory(pts)
        result["_mn"]    = mn
        result["_scale"] = scale

        # ── Direct trajectory analysis ────────────────────────────────────────
        # WHY direct (not rasterized): rasterizing then running approxPolyDP
        # sees post-rendering artifacts. Direct approxPolyDP sees the actual
        # drawing geometry.
        #
        # TWO epsilon values are used:
        #   ε_fine   (2%): counts significant direction changes
        #   ε_coarse (6%): counts only the dominant structural corners
        # By themselves, circle and square often produce similar traj_corners
        # (both ~4-6 at ε=5%).  The CRITICAL additional discriminator is
        # segment_curviness: for each segment between consecutive approxPolyDP
        # corners, measure arc_length / chord_length - 1.  A square side is
        # nearly straight (curviness ≈ 0.01), a circle arc is curved
        # (curviness ≈ 0.10-0.20). This reliably separates the two shapes.
        scaled_pts = ((pts - mn) * scale
                      + np.array([self.MARGIN, self.MARGIN])).astype(np.int32)
        traj_cnt   = scaled_pts.reshape(-1, 1, 2)
        traj_perim = cv2.arcLength(traj_cnt, False)
        if traj_perim > 1e-6:
            # Fine (ε=4%): circle gate — circle gives 7-9, polygons give 4-6
            fine_approx = cv2.approxPolyDP(traj_cnt, 0.04 * traj_perim, False)
            result["traj_corners"]  = len(fine_approx)
            result["approx_pts"]    = fine_approx
            result["seg_curviness"] = self._segment_curviness(
                scaled_pts, fine_approx.reshape(-1, 2)
            )
            # Coarse (ε=8%): single-ε fallback kept for reference
            coarse_approx = cv2.approxPolyDP(traj_cnt, 0.08 * traj_perim, False)
            result["coarse_corners"] = len(coarse_approx)

            # Robust multi-ε analysis — replaces single coarse_corners as
            # primary square/triangle feature
            rca = self._robust_corner_analysis(traj_cnt, traj_perim)
            result["robust_corners"]    = rca["robust_corners"]
            result["mean_turn_angle"]   = rca["mean_turn_angle"]   # degrees

        # ── Rasterized contour (circularity, solidity, hull defects) ─────────
        contours, _ = cv2.findContours(img, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        if not contours:
            return result

        cnt   = max(contours, key=cv2.contourArea)
        if len(cnt) < 5:
            return result

        area  = cv2.contourArea(cnt)
        perim = cv2.arcLength(cnt, True)
        if perim < 1e-6:
            return result

        # Circularity: 4πA/P² — 1.0 for a perfect circle
        result["circularity"]  = float(np.clip((4 * math.pi * area) / (perim * perim), 0, 1))
        result["contour_area"] = float(area)
        result["perimeter"]    = float(perim)

        # Rasterized poly_corners kept for reference (not primary feature)
        raster_approx = cv2.approxPolyDP(cnt, 0.02 * perim, True)
        result["poly_corners"] = len(raster_approx)

        # Convex hull metrics
        hull      = cv2.convexHull(cnt)
        hull_area = cv2.contourArea(hull)
        hull_perim = cv2.arcLength(hull, True)
        result["hull_area"]  = float(hull_area)
        result["solidity"]   = float(np.clip(area / max(hull_area, 1e-6), 0, 1))
        result["convexity"]  = float(np.clip(hull_perim / max(perim, 1e-6), 0, 2))

        result["hull_defect_depth"] = self._max_hull_defect(cnt, perim)

        # Angle variance from the direct trajectory approx (more accurate corners)
        traj_approx_stored = result.get("approx_pts")
        if traj_approx_stored is not None and len(traj_approx_stored) >= 3:
            result["angle_variance"] = self._angle_variance(traj_approx_stored)
        elif len(raster_approx) >= 3:
            result["angle_variance"] = self._angle_variance(raster_approx)

        result["is_closed"] = self._is_closed(pts)
        return result

    # ── Helpers ───────────────────────────────────────────────────────────────

    def _render_trajectory(self, pts: np.ndarray) -> Tuple[np.ndarray, float, np.ndarray]:
        """Render trajectory as a filled polygon. Returns (img, scale, mn).

        WHY fillPoly instead of polylines:
        A polylines stroke with any reasonable thickness leaves the interior
        completely empty (a thin ring). findContours then sees a hollow tube
        whose area is tiny, making circularity ≈ 0 for ALL shapes including
        circles.  fillPoly treats the trajectory as a closed polygon boundary
        and fills the enclosed region, giving correct area measurements:
          circle   → filled 64-gon → circularity ≈ 0.98
          square   → filled quadrilateral → circularity ≈ 0.79
          triangle → filled triangle → circularity ≈ 0.60
        """
        s  = self.IMG_SIZE - 2 * self.MARGIN
        mn = pts.min(axis=0)
        mx = pts.max(axis=0)
        rng = mx - mn
        scale  = s / max(rng.max(), 1e-6)
        offset = np.array([self.MARGIN, self.MARGIN], dtype=np.float64)
        scaled = ((pts - mn) * scale + offset).astype(np.int32)
        cnt_pts = scaled.reshape(-1, 1, 2)

        img = np.zeros((self.IMG_SIZE, self.IMG_SIZE), dtype=np.uint8)
        # Fill the interior — this is the key to correct circularity/solidity
        cv2.fillPoly(img, [cnt_pts], 255)
        # Also draw the outline closed (joins last→first) so thin convex-hull
        # gaps near the start/end of a drawing are filled
        cv2.polylines(img, [cnt_pts], True, 255, thickness=4)
        # Light dilation to smooth staircase aliasing on diagonal edges
        kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
        img    = cv2.dilate(img, kernel, iterations=1)
        return img, float(scale), mn

    def _max_hull_defect(self, cnt: np.ndarray, perim: float) -> float:
        """Normalised maximum convex-hull defect depth."""
        try:
            hull_idx = cv2.convexHull(cnt, returnPoints=False)
            if hull_idx is None or len(hull_idx) < 3:
                return 0.0
            defects = cv2.convexityDefects(cnt, hull_idx)
            if defects is None:
                return 0.0
            max_depth = float(defects[:, 0, 3].max()) / 256.0  # depth is in 1/256 px
            return float(np.clip(max_depth / max(perim, 1e-6), 0, 1))
        except Exception:
            return 0.0

    def _angle_variance(self, approx: np.ndarray) -> float:
        """Variance of interior polygon angles in degrees."""
        pts = approx.reshape(-1, 2).astype(np.float32)
        n   = len(pts)
        angles = []
        for i in range(n):
            a  = pts[(i - 1) % n]
            b  = pts[i]
            c  = pts[(i + 1) % n]
            v1 = a - b;  v2 = c - b
            l1 = np.linalg.norm(v1);  l2 = np.linalg.norm(v2)
            if l1 < 1e-6 or l2 < 1e-6:
                continue
            cos_a = float(np.clip(np.dot(v1, v2) / (l1 * l2), -1, 1))
            angles.append(math.degrees(math.acos(cos_a)))
        return float(np.var(angles)) if len(angles) >= 2 else 0.0

    def _is_closed(self, pts: np.ndarray) -> bool:
        if len(pts) < 5:
            return False
        total = float(np.linalg.norm(np.diff(pts, axis=0), axis=1).sum())
        gap   = float(np.linalg.norm(pts[-1] - pts[0]))
        return gap < total * 0.18

    def _robust_corner_analysis(self, traj_cnt: np.ndarray,
                                 traj_perim: float) -> Dict:
        """
        Stable corner count (median across 7 ε values) + mean exterior
        turning angle.

        WHY median across multiple ε:
        A single ε=8% gives ±1 corner depending on how sharply the user drew
        each corner and their drawing speed. Taking the median of
        ε ∈ {4%, 5%, 6%, 7%, 8%, 9%, 10%} suppresses single-run noise.

        WHY mean_turn_angle is the primary square-vs-triangle separator:
        The sum of exterior angles of any convex polygon = 360°.
          square   → 4 corners × 90°  = 360°  → mean ≈  90°
          triangle → 3 corners × 120° = 360°  → mean ≈ 120°
        These ranges barely overlap even for poorly drawn shapes (±25°).
        This is fundamentally more reliable than counting corners because it
        measures the GEOMETRY of the shape, not just how many direction changes
        approxPolyDP happened to find at a particular ε.
        """
        # ── Median corner count ───────────────────────────────────────────────
        epsilons = [0.04, 0.05, 0.06, 0.07, 0.08, 0.09, 0.10]
        counts = []
        for eps in epsilons:
            approx = cv2.approxPolyDP(traj_cnt, eps * traj_perim, False)
            counts.append(len(approx))
        robust_n = int(np.median(counts))

        # ── Mean exterior turning angle ───────────────────────────────────────
        # Use ε=7% for angle measurement: enough detail to find real corners
        # but aggressive enough to skip jitter bumps on straight sides.
        approx_7 = cv2.approxPolyDP(traj_cnt, 0.07 * traj_perim, False)
        corners  = approx_7.reshape(-1, 2).astype(np.float64)
        n        = len(corners)

        turn_angles = []
        for i in range(n):
            p0 = corners[(i - 1) % n]
            p1 = corners[i]
            p2 = corners[(i + 1) % n]
            v_in  = p1 - p0
            v_out = p2 - p1
            l_in  = np.linalg.norm(v_in)
            l_out = np.linalg.norm(v_out)
            if l_in < 1e-6 or l_out < 1e-6:
                continue
            # Interior angle between incoming and outgoing direction
            cos_a    = float(np.clip(np.dot(v_in, v_out) / (l_in * l_out), -1, 1))
            interior = math.degrees(math.acos(cos_a))
            # Exterior (turning) angle = 180° - interior
            # square interior ≈ 90°  → exterior ≈ 90°
            # triangle interior ≈ 60° → exterior ≈ 120°
            turn_angles.append(180.0 - interior)

        mean_turn = float(np.mean(turn_angles)) if turn_angles else 90.0

        return {"robust_corners": robust_n, "mean_turn_angle": mean_turn}

    def _segment_curviness(self, traj: np.ndarray, corners: np.ndarray) -> float:
        """
        Mean segment curviness = mean(arc_len/chord_len - 1) per segment.

        FIX vs old version: skip the first and last 20% of each segment.
        WHY: Gaussian smoothing rounds corners. approxPolyDP then places its
        corner point inside the rounded region, not at the true sharp vertex.
        The "segment" from one rounded corner to the next therefore INCLUDES
        part of the curve, inflating curviness for straight-sided shapes.
        Trimming 20% each end measures only the flat middle of each side.

          circle: arc is curved throughout  → curviness ≈ 0.10–0.20 (even trimmed)
          square: flat side in the middle   → curviness ≈ 0.00–0.02 (after trim)
        """
        if len(corners) < 2 or len(traj) < 4:
            return 0.0

        indices = []
        for c in corners:
            dists = np.linalg.norm(traj.astype(float) - c.astype(float), axis=1)
            indices.append(int(np.argmin(dists)))
        indices = sorted(set(indices))

        curviness_vals = []
        for i in range(len(indices) - 1):
            s, e = indices[i], indices[i + 1]
            seg_len = e - s
            if seg_len < 5:
                continue
            # Trim 20% from each end to exclude rounded corner regions
            trim = max(1, seg_len // 5)
            seg  = traj[s + trim: e - trim + 1].astype(float)
            if len(seg) < 2:
                continue
            chord_len = float(np.linalg.norm(seg[-1] - seg[0]))
            if chord_len < 1e-6:
                continue
            arc_len = float(np.linalg.norm(np.diff(seg, axis=0), axis=1).sum())
            curviness_vals.append(arc_len / chord_len - 1.0)

        return float(np.mean(curviness_vals)) if curviness_vals else 0.0


# ─────────────────────────────────────────────────────────────────────────────
# Stage 2 — Feature Extractor
# ─────────────────────────────────────────────────────────────────────────────

class FeatureExtractor:
    """
    Produce an 18-element feature vector from trajectory + contour analysis.

    Index  Name                Description
    -----  ----                -----------
    f0     circularity         4πA/P²   (1.0 = perfect circle)
    f1     traj_corners        approxPolyDP vertex count at ε=4%
    f2     aspect_ratio        min(w/h, h/w)  (square → 1, elongated → small)
    f3     solidity            contour area / hull area
    f4     convexity           hull perimeter / contour perimeter
    f5     hull_defect_depth   normalised max hull defect
    f6     angle_variance      polygon angle variance normalised to [0,1]
    f7     open_ratio          start-end gap / arc length  (closed → 0)
    f8     radius_variance     normalised variance of distances from centroid
    f9     symmetry_x          left/right reflection symmetry score
    f10    hu_1                first log-Hu moment
    f11    hu_2                second log-Hu moment
    f12    hu_3                third log-Hu moment
    f13    compactness         contour area / (IMG canvas area)
    f14    seg_curviness       arc/chord curviness, corner-trimmed (circle→high, square≈0)
    f15    coarse_corners      single ε=8% corner count (kept for reference)
    f16    robust_corners      median corner count across ε=4-10% (more stable)
    f17    mean_turn_angle_n   mean exterior turn angle normalised: (deg-60)/120
                               square≈0.25  triangle≈0.50  circle≈undefined
    """

    def __init__(self):
        self._preprocessor = TrajectoryPreprocessor()
        self._contour_analyzer = ContourAnalyzer()
        # Cached after each extract() call — read by ShapeClassifier for debug
        self.last_contour_info: Dict = {}

    def extract(self, points: List[Tuple[float, float]]) -> Optional[np.ndarray]:
        pts = self._preprocessor.process(points)
        if pts is None:
            return None

        info = self._contour_analyzer.analyze(pts)
        self.last_contour_info = info

        # Normalise trajectory to [0, 1] unit square
        mn   = pts.min(axis=0)
        mx   = pts.max(axis=0)
        rng  = mx - mn
        rng[rng < 1e-6] = 1e-6
        norm = (pts - mn) / rng
        cx, cy = norm.mean(axis=0)

        # f2: aspect ratio
        ar = float(rng[0] / max(rng[1], 1e-6))
        if ar > 1:
            ar = 1.0 / ar

        # f6: angle variance normalised (≈4500° max for very irregular polygon)
        angle_var_norm = float(np.clip(info["angle_variance"] / 4500.0, 0, 1))

        # f7: open ratio
        arc_len    = float(np.sum(np.linalg.norm(np.diff(pts, axis=0), axis=1)))
        open_ratio = float(np.linalg.norm(pts[-1] - pts[0])) / max(arc_len, 1e-6)

        # f8: radius variance
        dists = np.sqrt((norm[:, 0] - cx) ** 2 + (norm[:, 1] - cy) ** 2)
        r_var = float(dists.var())

        # f9: bilateral symmetry
        sym_x = self._symmetry_x(norm, cx)

        # f10-f12: Hu moments
        hu = self._hu_moments(norm)

        # f13: contour area fraction of canvas
        canvas_area = (self._contour_analyzer.IMG_SIZE - 2 * self._contour_analyzer.MARGIN) ** 2
        compactness = float(np.clip(info["contour_area"] / max(canvas_area, 1.0), 0, 1))

        # f14: segment curviness, corner-trimmed — clip to [0, 0.5]
        seg_curviness = float(np.clip(info["seg_curviness"], 0, 0.50))

        coarse_corners = float(min(info["coarse_corners"], 20))
        robust_corners = float(min(info.get("robust_corners", info["coarse_corners"]), 20))

        # f17: mean exterior turn angle normalised to [0, 1]
        # 60° → 0.0,  90° (square) → 0.25,  120° (triangle) → 0.50,  180° → 1.0
        raw_turn  = float(info.get("mean_turn_angle", 90.0))
        turn_norm = float(np.clip((raw_turn - 60.0) / 120.0, 0.0, 1.0))

        return np.array([
            info["circularity"],                       # f0
            float(min(info["traj_corners"], 20)),      # f1
            ar,                                        # f2
            info["solidity"],                          # f3
            info["convexity"],                         # f4
            info["hull_defect_depth"],                 # f5
            angle_var_norm,                            # f6
            open_ratio,                                # f7
            r_var,                                     # f8
            sym_x,                                     # f9
            hu[0],                                     # f10
            hu[1],                                     # f11
            hu[2],                                     # f12
            compactness,                               # f13
            seg_curviness,                             # f14
            coarse_corners,                            # f15
            robust_corners,                            # f16 — median multi-ε corners
            turn_norm,                                 # f17 — mean exterior turn angle
        ], dtype=np.float32)

    # ── Helpers ───────────────────────────────────────────────────────────────

    def _symmetry_x(self, pts: np.ndarray, cx: float) -> float:
        left  = pts[pts[:, 0] < cx]
        right = pts[pts[:, 0] >= cx]
        if len(left) < 3 or len(right) < 3:
            return 0.0
        mirrored = left.copy()
        mirrored[:, 0] = 2 * cx - mirrored[:, 0]
        l_hist, _ = np.histogram(mirrored[:, 1], bins=10, range=(0, 1))
        r_hist, _ = np.histogram(right[:, 1],    bins=10, range=(0, 1))
        l_hist = l_hist.astype(float) / (l_hist.sum() + 1e-6)
        r_hist = r_hist.astype(float) / (r_hist.sum() + 1e-6)
        return float(1.0 - np.abs(l_hist - r_hist).mean())

    def _hu_moments(self, pts: np.ndarray) -> np.ndarray:
        img    = np.zeros((200, 200), dtype=np.uint8)
        scaled = (pts * 190 + 5).astype(np.int32)
        cv2.polylines(img, [scaled.reshape(-1, 1, 2)], False, 255, 2)
        m  = cv2.moments(img)
        hu = cv2.HuMoments(m).flatten()[:3]
        hu = -np.sign(hu) * np.log10(np.abs(hu) + 1e-10)
        return hu.astype(np.float32)


# ─────────────────────────────────────────────────────────────────────────────
# Stage 3 — Rule-Based Classifier
# ─────────────────────────────────────────────────────────────────────────────

class RuleBasedClassifier:
    """
    Polygon-corner-count + circularity driven scorer.

    Decision rationale per shape
    ----------------------------
    CIRCLE
      Discriminator: circularity > ~0.65 AND many polygon corners (smooth
      curve → approxPolyDP keeps many vertices) AND low radius variance.
      WHY circularity is the primary feature: it is a single number that
      perfectly captures roundness, scale-invariant, and easy to threshold.

    SQUARE
      Discriminator: poly_corners ≈ 4, aspect_ratio near 1, low interior
      angle variance (all corners ≈ 90°), closed shape, no hull defects.
      WHY angle_variance instead of corner count alone: rectangles and
      rhombuses also have 4 corners — angle spread distinguishes them.

    TRIANGLE
      Discriminator: poly_corners ≈ 3, high solidity (filled shape),
      closed, NOT circular, moderate angle variance.
      WHY solidity: a triangle fills most of its bounding hull, unlike
      an irregular shape which has a large concave cutout.

    TRIANGLE
      Discriminator: poly_corners ≈ 3, high solidity (filled shape),
      closed, NOT circular, moderate angle variance.
    """

    def __init__(self, cfg: Settings):
        self.cfg = cfg

    def classify(self, feat: np.ndarray) -> Tuple[str, Dict[str, float]]:
        circularity    = float(feat[0])
        fine_corners   = float(feat[1])
        ar             = float(feat[2])
        solidity       = float(feat[3])
        open_ratio     = float(feat[7])
        r_var          = float(feat[8])
        seg_curviness  = float(feat[14]) if len(feat) > 14 else 0.0
        robust_corners = float(feat[16]) if len(feat) > 16 else (
                         float(feat[15]) if len(feat) > 15 else fine_corners)
        # Denormalise: turn_angle_norm = (deg - 60) / 120  →  deg = 60 + norm*120
        turn_norm      = float(feat[17]) if len(feat) > 17 else 0.25
        turn_deg       = 60.0 + turn_norm * 120.0   # degrees: square≈90, triangle≈120

        scores: Dict[str, float] = {}

        # ── Gate: curviness + corner count ───────────────────────────────────
        # Curviness separates circle (curved arcs) from polygons (straight sides).
        # Both conditions must hold for circle to open its gate.
        is_curved      = seg_curviness > 0.05
        gate_circle    = 1.0 if (fine_corners >= 6 and is_curved) else 0.02
        gate_square    = 1.0 if 3 <= robust_corners <= 6          else 0.05
        gate_triangle  = 1.0 if 2 <= robust_corners <= 5          else 0.05

        # Straight-sides reward: prevents curved shapes from scoring as polygons
        straight_sides = float(np.clip(1.0 - seg_curviness / 0.06, 0, 1))

        # ── Circle ──────────────────────────────────────────────────────────
        c_circ  = float(np.clip(circularity / 0.85, 0, 1))
        c_rvar  = max(0.0, 1.0 - r_var / 0.08)
        c_open  = max(0.0, 1.0 - open_ratio / 0.20)
        c_solid = float(np.clip(solidity / 0.85, 0, 1))
        scores["circle"] = float(np.clip(
            gate_circle * (
                c_circ  * 0.50
                + c_rvar  * 0.20
                + c_open  * 0.18
                + c_solid * 0.12
            ),
            0, 1
        ))

        # ── Square ──────────────────────────────────────────────────────────
        # PRIMARY new feature: sq_turn peaks at turn_deg ≈ 90°.
        # A hand-drawn square has corners averaging 80°-100° (exterior).
        # Triangle averages 105°-135° — these ranges barely overlap.
        # This replaces the old approach of relying solely on coarse_corners.
        sq_turn    = max(0.0, 1.0 - abs(turn_deg -  90.0) / 30.0)
        sq_corners = max(0.0, 1.0 - abs(robust_corners - 4.0) / 1.5)
        sq_circ    = float(np.clip((circularity - 0.65) / 0.30, 0, 1))
        sq_ar      = float(np.clip((ar - 0.60) / 0.40, 0, 1))
        sq_open    = max(0.0, 1.0 - open_ratio / 0.20)
        scores["square"] = float(np.clip(
            gate_square * (
                sq_turn      * 0.35   # primary: ~90° exterior angle per corner
                + sq_corners   * 0.25   # secondary: robust corner count ≈ 4
                + straight_sides * 0.18 # polygon signal: flat sides
                + sq_circ      * 0.12
                + sq_ar        * 0.06
                + sq_open      * 0.04
            ),
            0, 1
        ))

        # ── Triangle ────────────────────────────────────────────────────────
        # PRIMARY: tr_turn peaks at turn_deg ≈ 120°.
        # tr_locirc rewards LOW circularity — triangles are the least round.
        tr_turn    = max(0.0, 1.0 - abs(turn_deg - 120.0) / 35.0)
        tr_corners = max(0.0, 1.0 - abs(robust_corners - 3.0) / 1.5)
        tr_locirc  = float(np.clip((0.75 - circularity) / 0.30, 0, 1))
        tr_solid   = float(np.clip((solidity - 0.45) / 0.45, 0, 1))
        tr_open    = max(0.0, 1.0 - open_ratio / 0.20)
        scores["triangle"] = float(np.clip(
            gate_triangle * (
                tr_turn      * 0.35   # primary: ~120° exterior angle per corner
                + tr_corners   * 0.20   # secondary: robust corner count ≈ 3
                + straight_sides * 0.18 # polygon signal: flat sides
                + tr_locirc    * 0.18   # less round than square/circle
                + tr_solid     * 0.06
                + tr_open      * 0.03
            ),
            0, 1
        ))

        best = max(scores, key=lambda k: scores[k])
        return best, scores


# ─────────────────────────────────────────────────────────────────────────────
# Stage 4 — ML Classifier (KNN + SVM ensemble)
# ─────────────────────────────────────────────────────────────────────────────

class MLClassifier:
    """
    KNN + SVM ensemble trained on geometric feature vectors.

    Improvements over original:
    - MIN_SAMPLES_PER_CLASS raised from 8 → 50 for statistically sound models.
    - Z-score normalisation: SVM with RBF kernel is sensitive to feature
      scale; normalising each dimension to zero-mean unit-variance makes
      C and γ hyperparameters more stable across different drawing styles.
    - Normalisation parameters (mean, std) are persisted with the model so
      inference uses the same scale as training.
    """

    MIN_SAMPLES_PER_CLASS = 50

    def __init__(self):
        self._samples:   List[np.ndarray]           = []
        self._labels:    List[int]                  = []
        self._knn:       Optional[cv2.ml.KNearest]  = None
        self._svm:       Optional[cv2.ml.SVM]       = None
        self._trained:   bool                       = False
        self._feat_mean: Optional[np.ndarray]       = None
        self._feat_std:  Optional[np.ndarray]       = None
        self._load()

    # ── Public API ────────────────────────────────────────────────────────────

    def add_sample(self, feat: np.ndarray, shape: str):
        if shape not in SHAPES:
            return
        self._samples.append(feat.copy())
        self._labels.append(SHAPES.index(shape))
        if self._enough_data():
            self._train()

    def predict(self, feat: np.ndarray) -> Optional[Tuple[str, float]]:
        if not self._trained:
            return None
        X = self._normalise(feat.reshape(1, -1)).astype(np.float32)

        _, knn_res, neighbours, _ = self._knn.findNearest(X, k=5)
        knn_label = int(knn_res[0][0])
        knn_conf  = float(np.sum(neighbours == knn_label) / neighbours.size)

        svm_label = int(self._svm.predict(X)[1][0][0])

        if knn_label == svm_label:
            return SHAPES[knn_label], float(min(1.0, knn_conf * 1.1))
        return SHAPES[knn_label], float(knn_conf * 0.70)

    # ── Internal ──────────────────────────────────────────────────────────────

    def _enough_data(self) -> bool:
        from collections import Counter
        counts = Counter(self._labels)
        return all(counts.get(i, 0) >= self.MIN_SAMPLES_PER_CLASS
                   for i in range(len(SHAPES)))

    def _normalise(self, X: np.ndarray) -> np.ndarray:
        return (X - self._feat_mean) / (self._feat_std + 1e-8)

    def _train(self):
        X = np.array(self._samples, dtype=np.float32)
        y = np.array(self._labels,  dtype=np.int32)

        self._feat_mean = X.mean(axis=0)
        self._feat_std  = X.std(axis=0)
        X_n = self._normalise(X)

        self._knn = cv2.ml.KNearest_create()
        self._knn.train(X_n, cv2.ml.ROW_SAMPLE, y)

        self._svm = cv2.ml.SVM_create()
        self._svm.setKernel(cv2.ml.SVM_RBF)
        self._svm.setType(cv2.ml.SVM_C_SVC)
        self._svm.setC(10)
        self._svm.setGamma(0.5)
        self._svm.trainAuto(X_n, cv2.ml.ROW_SAMPLE, y)

        self._trained = True
        self._save()
        log.info("ML classifier retrained on %d samples", len(self._samples))

    def _save(self):
        try:
            MODEL_PATH.parent.mkdir(parents=True, exist_ok=True)
            with open(MODEL_PATH, "wb") as f:
                pickle.dump({
                    "samples": self._samples,
                    "labels":  self._labels,
                    "mean":    self._feat_mean,
                    "std":     self._feat_std,
                }, f)
        except Exception as e:
            log.warning("Could not save model: %s", e)

    def _load(self):
        if not MODEL_PATH.exists():
            return
        try:
            with open(MODEL_PATH, "rb") as f:
                data = pickle.load(f)
            self._samples   = data["samples"]
            self._labels    = data["labels"]
            self._feat_mean = data.get("mean")
            self._feat_std  = data.get("std")
            if self._enough_data():
                self._train()
                log.info("ML model loaded from %s", MODEL_PATH)
        except Exception as e:
            log.warning("Could not load model: %s", e)


# ─────────────────────────────────────────────────────────────────────────────
# Debug Overlay
# ─────────────────────────────────────────────────────────────────────────────

class DebugOverlay:
    """
    Renders live classification diagnostics directly on the video frame.

    Displays:
      - Feature values with mini bar charts (bottom-left panel)
      - Per-class confidence bars with predicted class highlighted (top-center)
      - Detected polygon corners projected onto the trajectory (red dots)
    """

    _FONT    = cv2.FONT_HERSHEY_SIMPLEX
    _LINE_AA = cv2.LINE_AA
    _SHAPE_COLORS = {
        "square":   (0,   200, 255),
        "circle":   (0,   255, 120),
        "triangle": (255, 140,   0),
    }

    def draw(
        self,
        frame:        np.ndarray,
        feat:         Optional[np.ndarray],
        scores:       Dict[str, float],
        prediction:   str,
        contour_info: Dict,
        points:       List[Tuple],
    ):
        """Draw debug overlay on frame (in-place). Safe to call every frame."""
        h, w = frame.shape[:2]

        if feat is not None:
            self._draw_feature_panel(frame, feat, h)

        if scores:
            self._draw_confidence_panel(frame, scores, prediction, w)

        if contour_info.get("approx_pts") is not None and len(points) > 5:
            self._draw_polygon_corners(frame, contour_info)

    # ── Panels ────────────────────────────────────────────────────────────────

    def _draw_feature_panel(self, frame: np.ndarray, feat: np.ndarray, h: int):
        labels = [
            ("circ",    feat[0],  1.0),
            ("corners", feat[1],  20.0),
            ("ar",      feat[2],  1.0),
            ("solid",   feat[3],  1.0),
            ("conv",    feat[4],  2.0),
            ("defect",  feat[5],  0.15),
            ("ang_var", feat[6],  1.0),
            ("open",    feat[7],  1.0),
            ("rvar",    feat[8],  0.20),
            ("sym",     feat[9],  1.0),
        ]
        x0, y0 = 8, h - 218
        overlay = frame.copy()
        cv2.rectangle(overlay, (x0 - 3, y0 - 8), (x0 + 190, h - 4), (12, 12, 12), -1)
        cv2.addWeighted(overlay, 0.62, frame, 0.38, 0, frame)
        cv2.putText(frame, "FEATURES", (x0, y0 + 8),
                    self._FONT, 0.40, (140, 140, 140), 1, self._LINE_AA)

        for i, (lbl, val, scale) in enumerate(labels):
            y   = y0 + 22 + i * 19
            bar = int(np.clip(val / max(scale, 1e-6), 0, 1) * 82)
            cv2.rectangle(frame, (x0 + 62, y - 11), (x0 + 62 + 82, y + 2),
                          (38, 38, 38), -1)
            cv2.rectangle(frame, (x0 + 62, y - 11), (x0 + 62 + bar, y + 2),
                          (0, 185, 110), -1)
            cv2.putText(frame, f"{lbl}:{val:.3f}", (x0, y),
                        self._FONT, 0.33, (190, 190, 190), 1, self._LINE_AA)

    def _draw_confidence_panel(self, frame: np.ndarray, scores: Dict[str, float],
                               prediction: str, w: int):
        x0, y0 = w // 2 - 85, 8
        panel_h = len(scores) * 22 + 24
        overlay = frame.copy()
        cv2.rectangle(overlay, (x0 - 4, y0), (x0 + 180, y0 + panel_h),
                      (12, 12, 12), -1)
        cv2.addWeighted(overlay, 0.58, frame, 0.42, 0, frame)

        cv2.putText(frame, f"PRED: {prediction.upper()}", (x0, y0 + 14),
                    self._FONT, 0.48, (255, 255, 255), 1, self._LINE_AA)

        for i, (shape, score) in enumerate(sorted(scores.items())):
            y     = y0 + 26 + i * 22
            color = self._SHAPE_COLORS.get(shape, (180, 180, 180))
            bold  = 2 if shape == prediction else 1
            cv2.rectangle(frame, (x0, y - 11), (x0 + 165, y + 4), (40, 40, 40), -1)
            cv2.rectangle(frame, (x0, y - 11),
                          (x0 + int(165 * score), y + 4), color, -1)
            cv2.putText(frame, f"{shape}: {score:.2f}", (x0 + 3, y),
                        self._FONT, 0.37, (255, 255, 255), bold, self._LINE_AA)

    def _draw_polygon_corners(self, frame: np.ndarray, contour_info: Dict):
        """Project approxPolyDP corners back to screen space and draw as dots."""
        approx = contour_info.get("approx_pts")
        mn     = contour_info.get("_mn")
        scale  = contour_info.get("_scale", 1.0)
        margin = 20

        if approx is None or mn is None or scale < 1e-6:
            return

        for pt in approx:
            px, py = float(pt[0][0]), float(pt[0][1])
            # Inverse of: scaled = (pts - mn) * scale + margin
            sx = int((px - margin) / scale + mn[0])
            sy = int((py - margin) / scale + mn[1])
            # Guard against out-of-bounds
            h, w = frame.shape[:2]
            if 0 <= sx < w and 0 <= sy < h:
                cv2.circle(frame, (sx, sy), 8,  (0, 0, 220), -1, self._LINE_AA)
                cv2.circle(frame, (sx, sy), 10, (255, 255, 255), 1, self._LINE_AA)


# ─────────────────────────────────────────────────────────────────────────────
# Top-Level ShapeClassifier  (public API unchanged)
# ─────────────────────────────────────────────────────────────────────────────

class ShapeClassifier:
    """
    Fuses rule-based and ML predictions.  Public API is identical to the
    original so main.py, tests, and tools require zero changes.

    Extra optional method:
        classifier.draw_debug(frame, points)   – call after classify()
    """

    def __init__(self, cfg: Settings):
        self.cfg       = cfg
        self.extractor = FeatureExtractor()
        self.rules     = RuleBasedClassifier(cfg)
        self.ml        = MLClassifier()
        self._debug    = DebugOverlay()

        # Cached state for draw_debug()
        self._last_feat:    Optional[np.ndarray]  = None
        self._last_scores:  Dict[str, float]       = {}
        self._last_pred:    str                    = ""
        self._last_points:  List[Tuple]            = []

    # ── Primary API ───────────────────────────────────────────────────────────

    def classify(self, points: List[Tuple]) -> Tuple[str, float, Dict[str, float]]:
        """
        Returns (shape_name, confidence [0-1], score_dict).
        shape_name ∈ {square, circle, triangle}
        """
        feat = self.extractor.extract(points)
        if feat is None:
            return "circle", 0.0, {s: 0.0 for s in SHAPES}

        self._last_feat   = feat
        self._last_points = list(points)

        # Stage 3: rules
        _, rule_scores = self.rules.classify(feat)

        # Stage 4: ML (if trained)
        ml_result = self.ml.predict(feat)

        if ml_result is not None:
            ml_shape, ml_conf = ml_result
            final_scores = {}
            for s in SHAPES:
                rule_w = rule_scores.get(s, 0.0) * 0.40
                ml_w   = (ml_conf if s == ml_shape
                          else (1 - ml_conf) / (len(SHAPES) - 1)) * 0.60
                final_scores[s] = rule_w + ml_w
        else:
            final_scores = dict(rule_scores)

        best  = max(final_scores, key=lambda k: final_scores[k])
        total = sum(final_scores.values()) or 1.0
        conf  = final_scores[best] / total

        self._last_scores = final_scores
        self._last_pred   = best

        self._log_classification(feat, best, final_scores)
        return best, float(conf), final_scores

    def add_training_sample(self, points: List[Tuple], shape: str):
        """Feed a labelled sample to the ML classifier for online learning."""
        feat = self.extractor.extract(points)
        if feat is not None:
            self.ml.add_sample(feat, shape)
            log.info("Training sample added: %s", shape)

    def draw_debug(self, frame: np.ndarray, points: Optional[List[Tuple]] = None):
        """
        Render debug overlay on frame.  Call after classify() each frame.
        Optionally pass current raw points to get up-to-date corner dots.
        """
        self._debug.draw(
            frame,
            self._last_feat,
            self._last_scores,
            self._last_pred,
            self.extractor.last_contour_info,
            points if points is not None else self._last_points,
        )

    # ── Internal ──────────────────────────────────────────────────────────────

    def _log_classification(self, feat: np.ndarray, prediction: str,
                            scores: Dict[str, float]):
        curv          = float(feat[14]) if len(feat) > 14 else 0.0
        coarse        = float(feat[15]) if len(feat) > 15 else 0.0
        robust        = float(feat[16]) if len(feat) > 16 else coarse
        turn_deg      = 60.0 + float(feat[17]) * 120.0 if len(feat) > 17 else 90.0
        score_str     = "  ".join(f"{s}:{v:.2f}" for s, v in sorted(scores.items()))
        log.info(
            "Classify → %-8s | circ=%.3f  fine_c=%.0f  robust_c=%.0f  turn=%.1f°  "
            "curv=%.3f  ar=%.3f  solid=%.3f  open=%.3f  | %s",
            prediction.upper(),
            feat[0], feat[1], robust, turn_deg,
            curv, feat[2], feat[3], feat[7],
            score_str,
        )
