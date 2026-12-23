"""saksin — privacy-first motion delta library (standard library only).

sākṣin (साक्षिन्) means "witness": observation without judgement.
This package measures your own stability, symmetry, range-of-motion drift and
sway over time — comparing today's you against yesterday's you — with no
scores and no video stored.
"""
from .metrics import (
    angle_between,
    compare_to_baseline,
    frame_angles,
    mean_angle,
    rom_deg,
    rom_drift,
    sway_rms,
    sway_variance,
    symmetry_ratio,
)
from .specs import POSE_SPECS

__all__ = [
    "angle_between",
    "frame_angles",
    "mean_angle",
    "rom_deg",
    "symmetry_ratio",
    "sway_variance",
    "sway_rms",
    "rom_drift",
    "compare_to_baseline",
    "POSE_SPECS",
]

__version__ = "0.2.0"
