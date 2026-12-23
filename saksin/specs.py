"""saksin.specs — landmark triplets for the three sample poses.

These are *descriptive* measurement definitions (which joint, which three
landmarks) — not "ideal angle" targets.  sākṣin compares your own sessions
against each other; it does not grade against a canonical pose.
"""
from __future__ import annotations

POSE_SPECS: dict[str, dict] = {
    "tadasana": {
        "name_ko": "타다사나 (산 자세)",
        "name_en": "Mountain Pose",
        "angles": {
            "left_knee": ["LEFT_HIP", "LEFT_KNEE", "LEFT_ANKLE"],
            "right_knee": ["RIGHT_HIP", "RIGHT_KNEE", "RIGHT_ANKLE"],
            "left_elbow": ["LEFT_SHOULDER", "LEFT_ELBOW", "LEFT_WRIST"],
            "right_elbow": ["RIGHT_SHOULDER", "RIGHT_ELBOW", "RIGHT_WRIST"],
            "hip_line_left": ["LEFT_SHOULDER", "LEFT_HIP", "LEFT_ANKLE"],
            "hip_line_right": ["RIGHT_SHOULDER", "RIGHT_HIP", "RIGHT_ANKLE"],
        },
        "symmetry_pairs": {
            "knees": ("left_knee", "right_knee"),
            "elbows": ("left_elbow", "right_elbow"),
        },
        "sway_landmark": "LEFT_HIP",
    },
    "vrksasana": {
        "name_ko": "브릭샤사나 (나무 자세)",
        "name_en": "Tree Pose",
        "angles": {
            "standing_knee": ["LEFT_HIP", "LEFT_KNEE", "LEFT_ANKLE"],
            "lifted_knee": ["RIGHT_HIP", "RIGHT_KNEE", "RIGHT_ANKLE"],
            "left_elbow": ["LEFT_SHOULDER", "LEFT_ELBOW", "LEFT_WRIST"],
            "right_elbow": ["RIGHT_SHOULDER", "RIGHT_ELBOW", "RIGHT_WRIST"],
        },
        "symmetry_pairs": {
            "elbows": ("left_elbow", "right_elbow"),
        },
        "sway_landmark": "LEFT_HIP",
    },
    "virabhadrasana_2": {
        "name_ko": "비라바드라사나 II (전사 자세 II)",
        "name_en": "Warrior II",
        "angles": {
            "front_knee": ["LEFT_HIP", "LEFT_KNEE", "LEFT_ANKLE"],
            "back_knee": ["RIGHT_HIP", "RIGHT_KNEE", "RIGHT_ANKLE"],
            "left_elbow": ["LEFT_SHOULDER", "LEFT_ELBOW", "LEFT_WRIST"],
            "right_elbow": ["RIGHT_SHOULDER", "RIGHT_ELBOW", "RIGHT_WRIST"],
            "left_shoulder_line": ["LEFT_ELBOW", "LEFT_SHOULDER", "LEFT_HIP"],
            "right_shoulder_line": ["RIGHT_ELBOW", "RIGHT_SHOULDER", "RIGHT_HIP"],
        },
        "symmetry_pairs": {
            "elbows": ("left_elbow", "right_elbow"),
            "shoulder_lines": ("left_shoulder_line", "right_shoulder_line"),
        },
        "sway_landmark": "LEFT_HIP",
    },
}
