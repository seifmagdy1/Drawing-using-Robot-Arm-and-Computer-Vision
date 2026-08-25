"""
tests/test_classifier.py
=========================
Unit tests for the ShapeClassifier.
Generates synthetic point trajectories for each shape and
verifies the classifier returns the correct label.

Run with:  python -m pytest tests/ -v
"""

import math
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

import numpy as np
import pytest

from src.classification.shape_classifier import ShapeClassifier, FeatureExtractor
from config.settings import Settings


# ── Synthetic shape generators ─────────────────────────────────────────────

def make_circle(n=150, cx=300, cy=300, r=120, noise=2.0):
    angles = np.linspace(0, 2 * math.pi, n)
    pts = []
    for a in angles:
        x = cx + r * math.cos(a) + np.random.randn() * noise
        y = cy + r * math.sin(a) + np.random.randn() * noise
        pts.append((x, y))
    return pts


def make_square(n=200, cx=300, cy=300, side=200, noise=2.0):
    pts = []
    steps = n // 4
    half  = side / 2
    # 4 sides
    corners = [
        (cx - half, cy - half), (cx + half, cy - half),
        (cx + half, cy + half), (cx - half, cy + half),
        (cx - half, cy - half),
    ]
    for i in range(4):
        x0, y0 = corners[i]
        x1, y1 = corners[i + 1]
        for j in range(steps):
            t = j / steps
            x = x0 + (x1 - x0) * t + np.random.randn() * noise
            y = y0 + (y1 - y0) * t + np.random.randn() * noise
            pts.append((x, y))
    return pts


def make_triangle(n=150, cx=300, cy=300, r=130, noise=2.0):
    pts = []
    corners = [
        (cx + r * math.cos(math.radians(a)), cy + r * math.sin(math.radians(a)))
        for a in [-90, 150, 30, -90]
    ]
    steps = n // 3
    for i in range(3):
        x0, y0 = corners[i]
        x1, y1 = corners[i + 1]
        for j in range(steps):
            t = j / steps
            x = x0 + (x1 - x0) * t + np.random.randn() * noise
            y = y0 + (y1 - y0) * t + np.random.randn() * noise
            pts.append((x, y))
    return pts


def make_moon(n=150, cx=300, cy=300, r=120, noise=2.0):
    """Crescent: right arc + offset left arc, open shape."""
    pts = []
    # Outer arc (right half circle)
    for a in np.linspace(-math.pi / 2, math.pi / 2, n // 2):
        x = cx + r * math.cos(a) + np.random.randn() * noise
        y = cy + r * math.sin(a) + np.random.randn() * noise
        pts.append((x, y))
    # Inner arc going back (offset left)
    for a in np.linspace(math.pi / 2, -math.pi / 2, n // 2):
        x = cx + r * 0.55 * math.cos(a) + r * 0.3 + np.random.randn() * noise
        y = cy + r * math.sin(a) + np.random.randn() * noise
        pts.append((x, y))
    return pts


# ── Tests ─────────────────────────────────────────────────────────────────────

@pytest.fixture(scope="module")
def classifier():
    cfg = Settings()
    return ShapeClassifier(cfg)


@pytest.fixture(scope="module")
def extractor():
    return FeatureExtractor()


class TestFeatureExtractor:
    def test_returns_none_for_too_few_points(self, extractor):
        assert extractor.extract([(0, 0), (1, 1)]) is None

    def test_returns_12_features(self, extractor):
        pts = make_circle()
        feat = extractor.extract(pts)
        assert feat is not None
        assert feat.shape == (12,)

    def test_circle_low_radius_variance(self, extractor):
        feat = extractor.extract(make_circle(n=200, noise=1.0))
        # f0 should be very small for a circle
        assert feat[0] < 0.02, f"Circle radius variance too high: {feat[0]}"

    def test_square_aspect_ratio_near_one(self, extractor):
        feat = extractor.extract(make_square(n=300, noise=1.0))
        # f1 ≤ 1 always; should be close to 1 for square
        assert feat[1] > 0.75, f"Square aspect ratio too low: {feat[1]}"


class TestRuleBasedClassifier:
    def test_classify_circle(self, classifier):
        shape, conf, _ = classifier.classify(make_circle(n=200, noise=1.5))
        assert shape == "circle", f"Expected circle, got {shape}"
        assert conf > 0.3

    def test_classify_square(self, classifier):
        shape, conf, _ = classifier.classify(make_square(n=300, noise=1.5))
        assert shape == "square", f"Expected square, got {shape}"

    def test_classify_triangle(self, classifier):
        shape, conf, _ = classifier.classify(make_triangle(n=200, noise=1.5))
        assert shape == "triangle", f"Expected triangle, got {shape}"

    def test_classify_moon(self, classifier):
        shape, conf, _ = classifier.classify(make_moon(n=200, noise=1.5))
        assert shape == "moon", f"Expected moon, got {shape}"

    def test_confidence_sum_nonzero(self, classifier):
        _, _, scores = classifier.classify(make_circle())
        assert sum(scores.values()) > 0

    def test_all_scores_between_0_and_1(self, classifier):
        for maker in [make_circle, make_square, make_triangle, make_moon]:
            _, _, scores = classifier.classify(maker())
            for s, v in scores.items():
                assert 0.0 <= v <= 1.0, f"Score out of range for {s}: {v}"


class TestMLClassifier:
    def test_add_training_samples_and_classify(self, classifier):
        # Feed several samples per class
        for _ in range(10):
            classifier.add_training_sample(make_circle(noise=3.0),   "circle")
            classifier.add_training_sample(make_square(noise=3.0),   "square")
            classifier.add_training_sample(make_triangle(noise=3.0), "triangle")
            classifier.add_training_sample(make_moon(noise=3.0),     "moon")

        # After training, ML predictions should not crash
        shape, conf, _ = classifier.classify(make_circle(noise=2.0))
        assert shape in {"square", "circle", "triangle", "moon"}
        assert 0.0 <= conf <= 1.0


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
