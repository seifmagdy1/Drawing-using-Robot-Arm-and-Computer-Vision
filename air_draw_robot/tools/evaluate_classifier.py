"""
tools/evaluate_classifier.py
==============================
Evaluates the ShapeClassifier on synthetic test data and prints
a confusion matrix + per-class accuracy.

Usage:
    python tools/evaluate_classifier.py
"""

import sys
import math
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

import numpy as np
from collections import defaultdict

from src.classification.shape_classifier import ShapeClassifier, SHAPES
from config.settings import Settings


def make_circle(n=150, noise=3.0):
    cx, cy, r = 300, 300, 120
    angles = np.linspace(0, 2 * math.pi, n)
    return [(cx + r * math.cos(a) + np.random.randn() * noise,
             cy + r * math.sin(a) + np.random.randn() * noise) for a in angles]


def make_square(n=200, noise=3.0):
    cx, cy, s = 300, 300, 200
    half = s / 2
    corners = [(cx-half,cy-half),(cx+half,cy-half),(cx+half,cy+half),(cx-half,cy+half),(cx-half,cy-half)]
    pts = []
    steps = n // 4
    for i in range(4):
        x0, y0 = corners[i]
        x1, y1 = corners[i+1]
        for j in range(steps):
            t = j / steps
            pts.append((x0+(x1-x0)*t+np.random.randn()*noise,
                        y0+(y1-y0)*t+np.random.randn()*noise))
    return pts


def make_triangle(n=150, noise=3.0):
    cx, cy, r = 300, 300, 130
    corners = [(cx+r*math.cos(math.radians(a)), cy+r*math.sin(math.radians(a)))
               for a in [-90, 150, 30, -90]]
    pts = []
    steps = n // 3
    for i in range(3):
        x0, y0 = corners[i]
        x1, y1 = corners[i+1]
        for j in range(steps):
            t = j / steps
            pts.append((x0+(x1-x0)*t+np.random.randn()*noise,
                        y0+(y1-y0)*t+np.random.randn()*noise))
    return pts


def make_moon(n=150, noise=3.0):
    cx, cy, r = 300, 300, 120
    pts = []
    for a in np.linspace(-math.pi/2, math.pi/2, n//2):
        pts.append((cx+r*math.cos(a)+np.random.randn()*noise,
                    cy+r*math.sin(a)+np.random.randn()*noise))
    for a in np.linspace(math.pi/2, -math.pi/2, n//2):
        pts.append((cx+r*0.55*math.cos(a)+r*0.3+np.random.randn()*noise,
                    cy+r*math.sin(a)+np.random.randn()*noise))
    return pts


MAKERS = {
    "circle":   make_circle,
    "square":   make_square,
    "triangle": make_triangle,
    "moon":     make_moon,
}

N_TRIALS = 30


def main():
    cfg = Settings()
    clf = ShapeClassifier(cfg)

    print(f"Evaluating ShapeClassifier over {N_TRIALS} trials per class …\n")

    matrix = defaultdict(lambda: defaultdict(int))
    correct_total = 0
    total = 0

    for true_label, maker in MAKERS.items():
        for _ in range(N_TRIALS):
            pts = maker(noise=4.0)
            pred, conf, _ = clf.classify(pts)
            matrix[true_label][pred] += 1
            if pred == true_label:
                correct_total += 1
            total += 1

    # Print confusion matrix
    header = f"{'':12}" + "".join(f"{s:12}" for s in SHAPES)
    print(header)
    print("-" * (12 * (len(SHAPES) + 1)))
    for true_label in SHAPES:
        row = f"{true_label:12}"
        for pred_label in SHAPES:
            count = matrix[true_label][pred_label]
            row += f"{count:<12}"
        acc = matrix[true_label][true_label] / N_TRIALS * 100
        row += f"  → {acc:.0f}%"
        print(row)

    print("-" * (12 * (len(SHAPES) + 1)))
    overall = correct_total / total * 100
    print(f"\nOverall accuracy: {overall:.1f}%  ({correct_total}/{total})\n")


if __name__ == "__main__":
    main()
