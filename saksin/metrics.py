"""saksin.metrics — privacy-first motion delta metrics (standard library only).

This module compares *today's you* with *yesterday's you*.
It deliberately contains no scoring, grading, or "ideal angle" judgements —
only deltas, ratios, ranges, and variance measured from normalized keypoint frames.

Coordinate space
----------------
Frames are dictionaries `{"t": seconds, "landmarks": {NAME: [x, y] or [x, y, z]}}`
using normalized image coordinates (x, y in [0, 1], y down). 2D and 3D points
(both list/tuple and `{"x":..,"y":..,"z":..}` dicts) are accepted.

Landmark names follow the MediaPipe Pose 33-landmark naming convention
(LEFT_SHOULDER, LEFT_ELBOW, LEFT_WRIST, LEFT_HIP, LEFT_KNEE, LEFT_ANKLE, ...).
"""
from __future__ import annotations

import math
from typing import Any, Iterable, Mapping, Sequence

PointLike = Sequence[float] | Mapping[str, float]
Triplet = Sequence[str]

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
]


# ---------------------------------------------------------------------------
# geometry helpers
# ---------------------------------------------------------------------------

def point_of(p: PointLike) -> tuple[float, ...]:
    """Return a point as a tuple of floats from a sequence or {x,y[,z]} mapping."""
    if isinstance(p, Mapping):
        dims = [k for k in ("x", "y", "z") if k in p]
        if "x" not in p or "y" not in p:
            raise ValueError("mapping point must contain 'x' and 'y'")
        return tuple(float(p[k]) for k in dims)
    return tuple(float(v) for v in p)


def angle_between(a: PointLike, b: PointLike, c: PointLike) -> float:
    """Internal angle at vertex ``b`` formed by points a–b–c, in degrees (0..180).

    Works for 2D and 3D points; whichever dimensionality all three share is used.
    """
    pa, pb, pc = point_of(a), point_of(b), point_of(c)
    dims = min(len(pa), len(pb), len(pc))
    if dims < 2:
        raise ValueError("points need at least 2 coordinates")

    v1 = [pa[i] - pb[i] for i in range(dims)]
    v2 = [pc[i] - pb[i] for i in range(dims)]
    n1 = math.sqrt(sum(x * x for x in v1))
    n2 = math.sqrt(sum(x * x for x in v2))
    if n1 == 0.0 or n2 == 0.0:
        raise ValueError("degenerate angle: a point coincides with the vertex")
    cos = sum(x * y for x, y in zip(v1, v2)) / (n1 * n2)
    cos = max(-1.0, min(1.0, cos))
    return math.degrees(math.acos(cos))


def _landmarks(frame: Mapping[str, Any]) -> Mapping[str, Any]:
    if "landmarks" in frame and isinstance(frame["landmarks"], Mapping):
        return frame["landmarks"]
    return frame


def _trim(values: Sequence[float], trim_ratio: float = 0.1) -> list[float]:
    n = len(values)
    if n == 0:
        raise ValueError("no frames to measure")
    k = int(n * trim_ratio) if trim_ratio and trim_ratio > 0 else 0
    if 2 * k >= n:
        k = 0
    return list(values[k: n - k]) if k else list(values)


# ---------------------------------------------------------------------------
# joint angles
# ---------------------------------------------------------------------------

def frame_angles(frames: Sequence[Mapping[str, Any]], triplet: Triplet) -> list[float]:
    """Per-frame joint angle (degrees) for a landmark triplet (a, vertex, c)."""
    if len(triplet) != 3:
        raise ValueError("triplet must contain exactly 3 landmark names")
    out: list[float] = []
    for idx, frame in enumerate(frames):
        lms = _landmarks(frame)
        try:
            a, b, c = lms[triplet[0]], lms[triplet[1]], lms[triplet[2]]
        except KeyError as exc:
            raise ValueError(f"frame {idx}: missing landmark {exc}") from exc
        out.append(angle_between(a, b, c))
    return out


def mean_angle(frames: Sequence[Mapping[str, Any]], triplet: Triplet,
               trim_ratio: float = 0.1) -> float:
    """Trimmed mean of a joint angle across frames (degrees)."""
    vals = _trim(frame_angles(frames, triplet), trim_ratio)
    return sum(vals) / len(vals)


def rom_deg(frames: Sequence[Mapping[str, Any]], triplet: Triplet,
            trim_ratio: float = 0.1) -> float:
    """Range of motion (max − min joint angle, degrees) over the trimmed frames."""
    vals = _trim(frame_angles(frames, triplet), trim_ratio)
    return max(vals) - min(vals)


# ---------------------------------------------------------------------------
# symmetry
# ---------------------------------------------------------------------------

def symmetry_ratio(frames: Sequence[Mapping[str, Any]],
                   left_triplet: Triplet, right_triplet: Triplet,
                   trim_ratio: float = 0.1) -> float:
    """Left-right symmetry ratio in (0, 1]; 1.0 means perfectly symmetric.

    Computed as ``min(L, R) / max(L, R)`` from the trimmed mean angles of the
    left and right joint triplets: e.g. 0.92 means the smaller side is 8% shorter
    than the larger side.
    """
    l_ang = mean_angle(frames, left_triplet, trim_ratio)
    r_ang = mean_angle(frames, right_triplet, trim_ratio)
    hi = max(l_ang, r_ang)
    if hi <= 0.0:
        return 1.0
    return min(l_ang, r_ang) / hi


# ---------------------------------------------------------------------------
# stability / sway
# ---------------------------------------------------------------------------

def sway_variance(frames: Sequence[Mapping[str, Any]], landmark: str,
                  trim_ratio: float = 0.0) -> float:
    """Frame-to-frame sway variance for one landmark (normalized units²).

    Defined as the mean squared displacement between consecutive frames:
    ``mean( |p[t] − p[t−1]|² )``.  Zero means a perfectly still landmark;
    larger numbers mean more frame-to-frame movement.
    """
    pts = [point_of(_landmarks(f)[landmark]) for f in frames]
    if len(pts) < 2:
        return 0.0
    if trim_ratio and trim_ratio > 0:
        n = len(pts)
        k = int(n * trim_ratio)
        if 2 * k < n:
            pts = pts[k: n - k]
    ds: list[float] = []
    for i in range(1, len(pts)):
        dims = min(len(pts[i]), len(pts[i - 1]))
        ds.append(sum((pts[i][k] - pts[i - 1][k]) ** 2 for k in range(dims)))
    return sum(ds) / len(ds)


def sway_rms(frames: Sequence[Mapping[str, Any]], landmark: str,
             trim_ratio: float = 0.0) -> float:
    """Square root of :func:`sway_variance` — same units as normalized coordinates."""
    return math.sqrt(max(0.0, sway_variance(frames, landmark, trim_ratio)))


# ---------------------------------------------------------------------------
# session-over-session drift
# ---------------------------------------------------------------------------

def _session_mean_rom(session: Mapping[str, Any], triplet: Triplet,
                      trim_ratio: float) -> tuple[float, float]:
    frames = session["frames"]
    return (mean_angle(frames, triplet, trim_ratio),
            rom_deg(frames, triplet, trim_ratio))


def rom_drift(sessions: Iterable[Mapping[str, Any]], triplet: Triplet,
              trim_ratio: float = 0.1) -> list[dict]:
    """Track mean angle and ROM of one joint across sessions, relative to the first.

    Sessions are sorted by their ``day`` field (falling back to input order).
    Returns a list of dicts:
        session_id, day, mean_deg, rom_deg, delta_mean_deg, delta_rom_deg
    where the deltas are relative to the earliest (baseline) session.
    """
    ordered = sorted(sessions, key=lambda s: s.get("day", 0))
    out: list[dict] = []
    base_mean = base_rom = None
    for s in ordered:
        mean_d, rom_d = _session_mean_rom(s, triplet, trim_ratio)
        if base_mean is None:
            base_mean, base_rom = mean_d, rom_d
        out.append({
            "session_id": s.get("session_id", ""),
            "day": s.get("day"),
            "mean_deg": mean_d,
            "rom_deg": rom_d,
            "delta_mean_deg": mean_d - base_mean,
            "delta_rom_deg": rom_d - base_rom,
        })
    return out


def compare_to_baseline(baseline: Mapping[str, Any], current: Mapping[str, Any],
                        spec: Mapping[str, Any], trim_ratio: float = 0.1) -> dict:
    """Compare a current session against a baseline session for one pose spec.

    ``spec`` shape::

        {
          "name_ko": "...",
          "angles": {"left_knee": ["LEFT_HIP", "LEFT_KNEE", "LEFT_ANKLE"], ...},
          "symmetry_pairs": {"knees": ("left_knee", "right_knee"), ...},
          "sway_landmark": "LEFT_HIP",
        }

    Returns a dict with per-angle baseline/current/delta, per-pair symmetry
    ratio changes, and sway change.  No scores — only deltas.
    """
    trim = trim_ratio
    angles_out: dict[str, dict] = {}
    for name, triplet in spec.get("angles", {}).items():
        b_mean = mean_angle(baseline["frames"], triplet, trim)
        c_mean = mean_angle(current["frames"], triplet, trim)
        b_rom = rom_deg(baseline["frames"], triplet, trim)
        c_rom = rom_deg(current["frames"], triplet, trim)
        angles_out[name] = {
            "baseline_mean": b_mean,
            "current_mean": c_mean,
            "delta_mean": c_mean - b_mean,
            "baseline_rom": b_rom,
            "current_rom": c_rom,
            "delta_rom": c_rom - b_rom,
        }

    sym_out: dict[str, dict] = {}
    angle_defs = spec.get("angles", {})
    for pair_name, (left_key, right_key) in spec.get("symmetry_pairs", {}).items():
        b_sym = symmetry_ratio(baseline["frames"], angle_defs[left_key],
                               angle_defs[right_key], trim)
        c_sym = symmetry_ratio(current["frames"], angle_defs[left_key],
                               angle_defs[right_key], trim)
        sym_out[pair_name] = {
            "baseline": b_sym,
            "current": c_sym,
            "delta": c_sym - b_sym,
        }

    sway_out: dict = {}
    landmark = spec.get("sway_landmark")
    if landmark:
        b_sway = sway_rms(baseline["frames"], landmark, 0.0)
        c_sway = sway_rms(current["frames"], landmark, 0.0)
        sway_out = {
            "landmark": landmark,
            "baseline": b_sway,
            "current": c_sway,
            "delta": c_sway - b_sway,
            "change_pct": ((c_sway - b_sway) / b_sway * 100.0) if b_sway > 0 else 0.0,
        }

    return {
        "pose": current.get("pose", baseline.get("pose")),
        "name_ko": spec.get("name_ko", ""),
        "name_en": spec.get("name_en", ""),
        "baseline": {
            "session_id": baseline.get("session_id", ""),
            "day": baseline.get("day"),
            "date": baseline.get("date", ""),
        },
        "current": {
            "session_id": current.get("session_id", ""),
            "day": current.get("day"),
            "date": current.get("date", ""),
        },
        "day_span": (current.get("day", 0) or 0) - (baseline.get("day", 0) or 0),
        "angles": angles_out,
        "symmetry": sym_out,
        "sway": sway_out,
    }
