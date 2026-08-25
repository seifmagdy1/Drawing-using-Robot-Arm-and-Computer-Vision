"""
src/vision/shape_detector.py
=============================
Classifies a finger-drawn binary mask into one of three shape names:
  "triangle" | "square" | "circle"

Algorithm
---------
1. Morphological close + dilate to fill gaps in the drawn stroke.
2. Find the largest external contour.
3. Approximate polygon (Douglas-Peucker, epsilon = 4% of perimeter).
4. Vertex count:
     3  → triangle
     4  → square
     5+ → circularity test → circle or square fallback
"""
from __future__ import annotations

import math
from typing import Optional

import cv2
import numpy as np


def classify_drawing(mask: np.ndarray) -> Optional[str]:
    """
    Parameters
    ----------
    mask : uint8 grayscale image — white pixels = drawn stroke, black = background

    Returns
    -------
    "triangle", "square", "circle", or None (unrecognisable / too small)
    """
    # ── Close gaps left by finger movement between frames ─────────────────────
    closed = cv2.morphologyEx(
        mask,
        cv2.MORPH_CLOSE,
        np.ones((25, 25), np.uint8),
        iterations=2,
    )
    filled = cv2.dilate(closed, np.ones((15, 15), np.uint8), iterations=2)

    contours, _ = cv2.findContours(
        filled, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE
    )
    if not contours:
        return None

    contour = max(contours, key=cv2.contourArea)
    area    = cv2.contourArea(contour)

    if area < 2000:          # noise / too small
        return None

    peri   = cv2.arcLength(contour, True)
    approx = cv2.approxPolyDP(contour, 0.04 * peri, True)
    n      = len(approx)

    if n == 3:
        return "triangle"

    if n == 4:
        return "square"

    # 5+ vertices — decide circle vs square by circularity
    # Perfect circle → 1.0,  square → ~0.785
    circularity = (4.0 * math.pi * area / (peri * peri)) if peri > 0 else 0.0

    if circularity >= 0.60:
        return "circle"

    if n <= 7:
        return "square"     # roughly rectangular with rounded corners

    return "circle"          # many vertices, low circularity → still circle


def draw_classification_debug(
    frame:   np.ndarray,
    mask:    np.ndarray,
    shape:   Optional[str],
) -> None:
    """
    Overlay the processed contour and label onto frame in-place.
    Used only for visual debugging — does not affect classification logic.
    """
    closed = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((25, 25), np.uint8), iterations=2)
    filled = cv2.dilate(closed, np.ones((15, 15), np.uint8), iterations=2)
    contours, _ = cv2.findContours(filled, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not contours:
        return

    contour = max(contours, key=cv2.contourArea)
    cv2.drawContours(frame, [contour], -1, (0, 255, 180), 2)

    if shape:
        x, y, _, _ = cv2.boundingRect(contour)
        cv2.putText(frame, shape.upper(), (x, y - 10),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.9, (0, 255, 180), 2)
