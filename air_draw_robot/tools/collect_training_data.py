"""
tools/collect_training_data.py
================================
Interactive tool to collect labelled hand-drawing samples for
the ML classifier.

Usage:
    python tools/collect_training_data.py

Controls:
    1 → label = square
    2 → label = circle
    3 → label = triangle
    4 → label = moon
    SPACE → save current trajectory as labelled sample
    C → clear trajectory
    ESC → quit and save dataset
"""

import sys
import json
import time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

import cv2
import numpy as np

from src.tracking.hand_tracker import HandTracker
from src.utils.smoother import TrajectorySmoother
from src.classification.shape_classifier import ShapeClassifier, SHAPES
from config.settings import Settings

DATASET_PATH = Path("assets/training_dataset.json")
FONT = cv2.FONT_HERSHEY_DUPLEX
LABEL_COLORS = {
    "square":   (0,   200, 255),
    "circle":   (0,   255, 120),
    "triangle": (255, 140,   0),
    "moon":     (200,  80, 255),
}


def main():
    cfg        = Settings()
    tracker    = HandTracker(cfg)
    smoother   = TrajectorySmoother(cfg)
    classifier = ShapeClassifier(cfg)

    cap = cv2.VideoCapture(0)
    cap.set(cv2.CAP_PROP_FRAME_WIDTH,  1280)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT,  720)

    raw_points   = []
    current_label = "circle"
    dataset: list = []

    # Load existing dataset
    if DATASET_PATH.exists():
        with open(DATASET_PATH) as f:
            dataset = json.load(f)
        print(f"Loaded {len(dataset)} existing samples.")

    print("=== Training Data Collector ===")
    print("1=square  2=circle  3=triangle  4=moon")
    print("SPACE=save  C=clear  ESC=quit")

    while True:
        ret, frame = cap.read()
        if not ret:
            continue

        frame = cv2.flip(frame, 1)
        h, w  = frame.shape[:2]

        # Track
        result = tracker.process(frame)
        if result.detected and result.gesture == "drawing":
            tip = result.index_tip
            raw_points.append(tip)
            if len(raw_points) > cfg.max_trajectory_len:
                raw_points.pop(0)

        # Draw trajectory
        smooth = smoother.get_smoothed(raw_points)
        color  = LABEL_COLORS.get(current_label, (255, 255, 255))
        for i in range(1, len(smooth)):
            cv2.line(frame,
                     (int(smooth[i-1][0]), int(smooth[i-1][1])),
                     (int(smooth[i][0]),   int(smooth[i][1])),
                     color, 3, cv2.LINE_AA)

        # HUD
        counts = {s: sum(1 for d in dataset if d["label"] == s) for s in SHAPES}
        cv2.putText(frame, f"Label: {current_label.upper()}", (20, 50),
                    FONT, 1.2, color, 2, cv2.LINE_AA)
        cv2.putText(frame, f"Samples: {counts}", (20, 85),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.55, (200, 200, 200), 1, cv2.LINE_AA)
        cv2.putText(frame, "SPACE=save  C=clear  ESC=quit  1/2/3/4=label",
                    (20, h - 20), cv2.FONT_HERSHEY_SIMPLEX, 0.5,
                    (150, 150, 150), 1, cv2.LINE_AA)

        cv2.imshow("Training Data Collector", frame)
        key = cv2.waitKey(1) & 0xFF

        if key == 27:      # ESC
            break
        elif key == ord('1'): current_label = "square"
        elif key == ord('2'): current_label = "circle"
        elif key == ord('3'): current_label = "triangle"
        elif key == ord('4'): current_label = "moon"
        elif key == ord('c'):
            raw_points = []
        elif key == ord(' '):
            if len(smooth) >= cfg.min_points:
                entry = {"label": current_label, "points": smooth}
                dataset.append(entry)
                # Also feed to live ML classifier
                classifier.add_training_sample(smooth, current_label)
                print(f"✅ Saved sample — {current_label} (total: {len(dataset)})")
                raw_points = []
            else:
                print(f"⚠ Too few points ({len(smooth)} < {cfg.min_points}), skipping")

    cap.release()
    cv2.destroyAllWindows()

    # Persist dataset
    DATASET_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(DATASET_PATH, "w") as f:
        json.dump(dataset, f, indent=2)
    print(f"\nDataset saved to {DATASET_PATH} ({len(dataset)} samples)")


if __name__ == "__main__":
    main()
