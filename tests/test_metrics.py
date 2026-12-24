"""tests/test_metrics.py — saksin.metrics 단위 테스트 (표준 unittest)."""
from __future__ import annotations

import csv
import io
import json
import math
import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from saksin.metrics import (  # noqa: E402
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
from saksin.specs import POSE_SPECS  # noqa: E402


def _point_for_angle(angle_deg: float) -> tuple[float, float]:
    """Vertex B so that angle A(0,0) – B – C(1,0) equals angle_deg."""
    h = 0.5 / math.tan(math.radians(angle_deg) / 2.0)
    return (0.5, h)


def _frames_angle(prefix: str, angle_deg: float, n: int = 12) -> list[dict]:
    bx, by = _point_for_angle(angle_deg)
    return [
        {"t": i / 30.0, "landmarks": {
            f"{prefix}_A": [0.0, 0.0], f"{prefix}_B": [bx, by], f"{prefix}_C": [1.0, 0.0],
        }}
        for i in range(n)
    ]


def _merge_frames(*frame_lists: list[dict]) -> list[dict]:
    n = len(frame_lists[0])
    out = []
    for i in range(n):
        lms = {}
        for fl in frame_lists:
            lms.update(fl[i]["landmarks"])
        out.append({"t": i / 30.0, "landmarks": lms})
    return out


class TestAngleBetween(unittest.TestCase):
    def test_right_angle_2d(self):
        self.assertAlmostEqual(angle_between((0, 0), (1, 0), (1, 1)), 90.0, places=6)

    def test_straight_angle(self):
        self.assertAlmostEqual(angle_between((0, 0), (0, 1), (0, 2)), 180.0, places=6)

    def test_45_deg(self):
        self.assertAlmostEqual(angle_between((1, 0), (0, 0), (1, 1)), 45.0, places=6)

    def test_3d_and_dict_points(self):
        a = {"x": 1.0, "y": 0.0, "z": 0.0}
        b = {"x": 0.0, "y": 0.0, "z": 0.0}
        c = {"x": 1.0, "y": 1.0, "z": 0.0}
        self.assertAlmostEqual(angle_between(a, b, c), 45.0, places=6)
        self.assertAlmostEqual(angle_between((0, 0, 0), (1, 0, 0), (0, 1, 0)), 45.0, places=6)

    def test_degenerate_raises(self):
        with self.assertRaises(ValueError):
            angle_between((0, 0), (0, 0), (1, 0))


class TestAngleSeries(unittest.TestCase):
    def test_frame_angles_and_mean(self):
        frames = _frames_angle("X", 90.0)
        vals = frame_angles(frames, ["X_A", "X_B", "X_C"])
        self.assertEqual(len(vals), 12)
        self.assertTrue(all(abs(v - 90.0) < 1e-6 for v in vals))
        self.assertAlmostEqual(mean_angle(frames, ["X_A", "X_B", "X_C"]), 90.0, places=6)

    def test_missing_landmark_raises(self):
        frames = [{"t": 0, "landmarks": {"A": [0, 0]}}]
        with self.assertRaises(ValueError):
            frame_angles(frames, ["A", "B", "C"])

    def test_rom(self):
        bx, by = _point_for_angle(90.0)
        frames = []
        for i, ang in enumerate([80.0, 90.0, 100.0, 90.0, 85.0]):
            b = _point_for_angle(ang)
            frames.append({"t": i / 30, "landmarks": {"A": [0, 0], "B": list(b), "C": [1, 0]}})
        # trim 0 to keep all five frames
        self.assertAlmostEqual(rom_deg(frames, ["A", "B", "C"], trim_ratio=0.0), 20.0, places=4)

    def test_trim_drops_outliers(self):
        frames = []
        for ang in [10.0, 90.0, 90.0, 90.0, 90.0, 90.0, 90.0, 90.0, 90.0, 90.0]:
            b = _point_for_angle(ang)
            frames.append({"t": 0, "landmarks": {"A": [0, 0], "B": list(b), "C": [1, 0]}})
        # trimming 10% of each side removes the 10° first frame
        self.assertAlmostEqual(mean_angle(frames, ["A", "B", "C"], trim_ratio=0.1), 90.0, places=4)


class TestSymmetry(unittest.TestCase):
    def test_perfect_symmetry(self):
        frames = _merge_frames(_frames_angle("L", 90.0), _frames_angle("R", 90.0))
        r = symmetry_ratio(frames, ["L_A", "L_B", "L_C"], ["R_A", "R_B", "R_C"])
        self.assertAlmostEqual(r, 1.0, places=6)

    def test_left_right_ratio(self):
        frames = _merge_frames(_frames_angle("L", 100.0), _frames_angle("R", 80.0))
        r = symmetry_ratio(frames, ["L_A", "L_B", "L_C"], ["R_A", "R_B", "R_C"])
        self.assertAlmostEqual(r, 80.0 / 100.0, places=6)


class TestSway(unittest.TestCase):
    def test_static_is_zero(self):
        frames = [{"t": i / 30, "landmarks": {"LEFT_HIP": [0.5, 0.5]}} for i in range(10)]
        self.assertAlmostEqual(sway_variance(frames, "LEFT_HIP"), 0.0, places=12)
        self.assertAlmostEqual(sway_rms(frames, "LEFT_HIP"), 0.0, places=12)

    def test_oscillation(self):
        # alternating x: 0.5±0.01 → every step moves 0.02 → squared displacement 0.0004
        frames = [
            {"t": i / 30, "landmarks": {"LEFT_HIP": [0.5 + (0.01 if i % 2 else -0.01), 0.5]}}
            for i in range(10)
        ]
        self.assertAlmostEqual(sway_variance(frames, "LEFT_HIP"), 0.0004, places=10)
        self.assertAlmostEqual(sway_rms(frames, "LEFT_HIP"), 0.02, places=8)

    def test_3d_sway(self):
        frames = [
            {"t": i / 30, "landmarks": {"H": [0.5, 0.5, 0.1 * i]}}
            for i in range(5)
        ]
        # each step dz = 0.1 → squared 0.01
        self.assertAlmostEqual(sway_variance(frames, "H"), 0.01, places=10)


class TestDriftAndBaseline(unittest.TestCase):
    def setUp(self):
        # sessions with left knee angle 150 → 160 → 175 and small ROM
        def sess(sid, day, ang):
            bx, by = _point_for_angle(ang)
            fr = [
                {"t": i / 30, "landmarks": {
                    "LEFT_HIP": [0.0, 0.0], "LEFT_KNEE": [bx, by], "LEFT_ANKLE": [1.0, 0.0],
                    "RIGHT_HIP": [0.0, 0.0], "RIGHT_KNEE": [bx, by], "RIGHT_ANKLE": [1.0, 0.0],
                }}
                for i in range(10)
            ]
            return {"session_id": sid, "pose": "tadasana", "day": day, "date": f"2026-01-{day:02d}",
                    "frames": fr}

        self.sessions = [sess("s30", 30, 170.0), sess("s1", 1, 150.0), sess("s7", 7, 160.0)]
        self.spec = {
            "name_ko": "테스트",
            "angles": {"left_knee": ["LEFT_HIP", "LEFT_KNEE", "LEFT_ANKLE"],
                       "right_knee": ["RIGHT_HIP", "RIGHT_KNEE", "RIGHT_ANKLE"]},
            "symmetry_pairs": {"knees": ("left_knee", "right_knee")},
            "sway_landmark": "LEFT_HIP",
        }

    def test_rom_drift_order_and_deltas(self):
        rows = rom_drift(self.sessions, ["LEFT_HIP", "LEFT_KNEE", "LEFT_ANKLE"])
        self.assertEqual([r["day"] for r in rows], [1, 7, 30])
        self.assertAlmostEqual(rows[0]["mean_deg"], 150.0, places=4)
        self.assertAlmostEqual(rows[1]["delta_mean_deg"], 10.0, places=4)
        self.assertAlmostEqual(rows[2]["delta_mean_deg"], 20.0, places=4)
        self.assertEqual(rows[0]["delta_rom_deg"], 0.0)

    def test_compare_to_baseline(self):
        s1 = next(s for s in self.sessions if s["day"] == 1)
        s30 = next(s for s in self.sessions if s["day"] == 30)
        c = compare_to_baseline(s1, s30, self.spec)
        self.assertEqual(c["day_span"], 29)
        self.assertAlmostEqual(c["angles"]["left_knee"]["delta_mean"], 20.0, places=4)
        self.assertAlmostEqual(c["symmetry"]["knees"]["baseline"], 1.0, places=5)
        self.assertAlmostEqual(c["symmetry"]["knees"]["current"], 1.0, places=5)
        self.assertIn("change_pct", c["sway"])

    def test_compare_detects_asymmetry_change(self):
        s1 = next(s for s in self.sessions if s["day"] == 1)
        s30 = next(s for s in self.sessions if s["day"] == 30)
        # bend the right leg less in the current session → symmetry ratio drops
        bx, by = _point_for_angle(150.0)
        for f in s30["frames"]:
            f["landmarks"]["RIGHT_KNEE"] = [bx, by]
        c = compare_to_baseline(s1, s30, self.spec)
        self.assertLess(c["symmetry"]["knees"]["current"], 1.0)
        self.assertLess(c["symmetry"]["knees"]["delta"], 0.0)


class TestSampleSessions(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = json.loads((REPO_ROOT / "data" / "sample_sessions.json").read_text(encoding="utf-8"))
        cls.sessions = cls.doc["sessions"]

    def test_shape(self):
        self.assertEqual(len(self.sessions), 9)
        self.assertEqual({s["day"] for s in self.sessions}, {1, 7, 30})
        self.assertEqual({s["pose"] for s in self.sessions}, {"tadasana", "vrksasana", "virabhadrasana_2"})
        for s in self.sessions:
            self.assertEqual(len(s["frames"]), 20)
            self.assertEqual(len(s["frames"][0]["landmarks"]), 12)

    def test_sway_decreases_from_day1_to_day30(self):
        for pose in ("tadasana", "vrksasana", "virabhadrasana_2"):
            spec = POSE_SPECS[pose]
            ss = sorted([s for s in self.sessions if s["pose"] == pose], key=lambda s: s["day"])
            d1 = sway_rms(ss[0]["frames"], spec["sway_landmark"])
            d30 = sway_rms(ss[-1]["frames"], spec["sway_landmark"])
            self.assertGreater(d1, d30, f"{pose}: day1 sway should exceed day30 sway")

    def test_compare_known_pose(self):
        spec = POSE_SPECS["tadasana"]
        ss = sorted([s for s in self.sessions if s["pose"] == "tadasana"], key=lambda s: s["day"])
        c = compare_to_baseline(ss[0], ss[-1], spec)
        self.assertEqual(c["day_span"], 29)
        self.assertGreater(c["angles"]["left_knee"]["delta_mean"], 5.0)
        self.assertGreater(c["symmetry"]["knees"]["delta"], 0.0)


class TestHtmlReport(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import importlib.util
        spec = importlib.util.spec_from_file_location(
            "demo_diff", REPO_ROOT / "scripts" / "demo_diff.py")
        cls.mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.mod)  # type: ignore[union-attr]
        cls.meta, cls.sessions = cls.mod.load_sessions(cls.mod.DEFAULT_INPUT)
        cls.reports = cls.mod.build_pose_reports(cls.sessions)
        cls.doc = cls.mod.render_html(cls.meta, cls.reports)

    def test_render_has_core_parts(self):
        for needle in ("<svg", "타다사나", "브릭샤사나", "비라바드라사나", "sākṣin", "합성 샘플"):
            self.assertIn(needle, self.doc)

    def test_v03_interactive_parts(self):
        for needle in ('id="poseTabs"', 'class="pose-tab', 'pose-panel', 'data-role="chips"',
                       'class="cmp-chip', 'class="btn report-dl"', 'data-role="delta"',
                       'data-role="sway"', 'data-role="sym"', 'data-role="romtable"',
                       'id="saksinData"', "function compare(", "function downloadReport(",
                       "showPose", "svgDeltaBars", "svgTriBars", "svgSymmetryBars"):
            self.assertIn(needle, self.doc)

    def test_embedded_pose_data_roundtrip(self):
        import re
        m = re.search(r'<script id="saksinData" type="application/json">(.*?)</script>', self.doc, re.S)
        self.assertIsNotNone(m)
        data = json.loads(m.group(1).replace("<\\/", "</"))
        poses = [p["pose"] for p in data["poses"]]
        self.assertEqual(poses, ["tadasana", "vrksasana", "virabhadrasana_2"])
        tada = data["poses"][0]
        self.assertEqual([d["day"] for d in tada["days"]], [1, 7, 30])
        self.assertIn("left_knee", tada["angles"])
        self.assertEqual(set(tada["pairs"]), {"knees", "elbows"})
        self.assertIn("mean", tada["days"][0]["angles"]["left_knee"])
        self.assertIn("rom", tada["days"][0]["angles"]["left_knee"])
        self.assertGreater(tada["days"][0]["symmetry"]["knees"], 0.9)
        self.assertEqual(data["frames_per_session"], 20)

    def test_chips_cover_three_pairs_per_pose(self):
        # 3 days → 6 ordered pairs (bi != ci) per pose panel in SSR markup
        self.assertEqual(self.doc.count('class="cmp-chip"') + self.doc.count('class="cmp-chip active"'),
                         6 * len(self.reports))

    def test_no_scoring_language(self):
        lower = self.doc.lower()
        for bad in ("/100", "100점", "점수:", "grade:", "ranking", "등급:"):
            self.assertNotIn(bad, lower)
        # "점수" only appears in the anti-scoring philosophy statements
        for line in self.doc.splitlines():
            if "점수" in line or "score" in line.lower():
                self.assertTrue(
                    ("없습니다" in line) or ("No scores" in line) or ("판단하지" in line),
                    f"unexpected scoring wording: {line[:120]}",
                )

    def test_report_download_is_delta_only(self):
        self.assertIn('note: "Deltas against your own earlier session only. No scores, grades or targets.', self.doc)
        self.assertIn('a.download = "saksin_report_', self.doc)

    def test_v04_related_demos_footer(self):
        for needle in ("related-demos", "Related Open-Source Demos",
                       'href="https://leeyoungjin-git.github.io/saksin-motion-diff/" aria-current="page"',
                       "@media (max-width:480px)"):
            self.assertIn(needle, self.doc)
        for slug in ("g2b-b2b-kpi-template", "icfr-control-tester", "cognitive-ledger",
                     "personal-stress-engine", "yoga-pose-check-poc"):
            self.assertIn(f"https://leeyoungjin-git.github.io/{slug}/", self.doc)


    def test_v05_baseline_note_toggle_and_delta_legend(self):
        for needle in ('id="baselineNote"', 'id="baselineToggle"', 'id="baselineBody"',
                       'aria-expanded="true"', 'aria-controls="baselineBody"',
                       "bnToggle.addEventListener", "baselineNote", "collapsed",
                       "어제의 나와 오늘의 나만 비교합니다", "v0.5",
                       'class="delta-legend"', 'class="dl-chip pos"', 'class="dl-chip neg"',
                       'class="dl-chip base"', 'class="dl-chip cur"',
                       "각도 증가", "각도 감소", "기준 세션", "비교 세션"):
            self.assertIn(needle, self.doc)
        # legend chip set repeated for every pose panel
        self.assertEqual(self.doc.count('class="delta-legend"'), len(self.reports))
        # toggle sits above the pose panels and collapses the body by default state
        self.assertLess(self.doc.index('id="baselineNote"'), self.doc.index('id="poseTabs"'))


class TestV06SortThresholdAndPlayback(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import importlib.util
        spec = importlib.util.spec_from_file_location(
            "demo_diff", REPO_ROOT / "scripts" / "demo_diff.py")
        cls.mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.mod)  # type: ignore[union-attr]
        cls.meta, cls.sessions = cls.mod.load_sessions(cls.mod.DEFAULT_INPUT)
        cls.reports = cls.mod.build_pose_reports(cls.sessions)
        cls.doc = cls.mod.render_html(cls.meta, cls.reports)

    def test_sorted_angle_items(self):
        items = [("b", 3.0), ("a", -12.0), ("c", 9.5)]
        self.assertEqual(self.mod.sorted_angle_items(items, "default"), items)
        self.assertEqual([n for n, _ in self.mod.sorted_angle_items(items, "abs")],
                         ["a", "c", "b"])
        tie = [("b", 5.0), ("a", -5.0)]
        self.assertEqual([n for n, _ in self.mod.sorted_angle_items(tie, "abs")], ["a", "b"])

    def test_filter_angle_items_threshold(self):
        items = [("a", 1.0), ("b", -2.5), ("c", 3.5)]
        self.assertEqual(self.mod.filter_angle_items(items, 0), items)
        self.assertEqual([n for n, _ in self.mod.filter_angle_items(items, 3.0)], ["c"])
        self.assertEqual(self.mod.filter_angle_items(items, 5.0), [])

    def test_html_v06_sort_threshold_playback(self):
        for needle in ('data-role="deltaSort"', 'data-role="deltaThreshold"',
                       'data-sort="abs"', "큰 변화순", "기본순", "변화 임계값",
                       "|Δ| ≥ 3°", "data-role=\"thresholdNote\"", 'id="playBtn"',
                       'id="playStatus"', "togglePlay", "advancePair", "setInterval",
                       "일시정지", "비교 구간 자동 재생", "dim-row", "empty-delta",
                       "sortedAngleItems", "filterAngleItems", "v0.6"):
            self.assertIn(needle, self.doc)
        # 포즈 패널마다 1개 SSR 마크업 + JS 셀렉터 1개
        self.assertEqual(self.doc.count('data-role="deltaSort"'), len(self.reports) + 1)
        self.assertEqual(self.doc.count('data-role="deltaThreshold"'), len(self.reports) + 1)
        self.assertLess(self.doc.index('id="poseTabs"'), self.doc.index('id="playBtn"'))


class TestV07TopJointsCsvAndPlaybackControls(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import importlib.util
        spec = importlib.util.spec_from_file_location(
            "demo_diff", REPO_ROOT / "scripts" / "demo_diff.py")
        cls.mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.mod)  # type: ignore[union-attr]
        cls.meta, cls.sessions = cls.mod.load_sessions(cls.mod.DEFAULT_INPUT)
        cls.reports = cls.mod.build_pose_reports(cls.sessions)
        cls.doc = cls.mod.render_html(cls.meta, cls.reports)

    def test_top_changed_joints(self):
        c = self.reports[0]["cmp_latest"]
        top = self.mod.top_changed_joints(c["angles"], 3)
        self.assertEqual([t["name"] for t in top], ["left_elbow", "right_elbow", "hip_line_left"])
        self.assertEqual([t["rank"] for t in top], [1, 2, 3])
        self.assertAlmostEqual(top[0]["delta"], 14.78, places=2)
        # |Δ| 내림차순
        ranked_abs = sorted((abs(a["delta_mean"]) for a in c["angles"].values()), reverse=True)
        for i, t in enumerate(top):
            self.assertAlmostEqual(abs(t["delta"]), ranked_abs[i], places=6)
        # 동률은 이름 오름차순
        tie = {"b": {"delta_mean": 5.0, "delta_rom": 0}, "a": {"delta_mean": -5.0, "delta_rom": 0}}
        self.assertEqual([t["name"] for t in self.mod.top_changed_joints(tie, 2)], ["a", "b"])
        self.assertEqual(self.mod.top_changed_joints({}, 3), [])
        self.assertEqual(len(self.mod.top_changed_joints(c["angles"], 10)), len(c["angles"]))

    def test_build_report_csv(self):
        c = self.reports[0]["cmp_latest"]
        text = self.mod.build_report_csv(c)
        rows = list(csv.reader(io.StringIO(text)))
        self.assertEqual(rows[0], self.mod.REPORT_CSV_COLUMNS)
        self.assertEqual(rows[0], ["pose", "baseline_day", "current_day", "kind", "item",
                                   "baseline", "current", "delta", "extra"])
        kinds = [r[3] for r in rows[1:]]
        self.assertEqual(kinds.count("angle"), len(c["angles"]))
        self.assertEqual(kinds.count("symmetry"), len(c["symmetry"]))
        self.assertEqual(kinds.count("sway"), 1)
        self.assertEqual(len(rows) - 1, len(c["angles"]) + len(c["symmetry"]) + 1)
        self.assertTrue(all(r[0] == "tadasana" and r[1] == "1" and r[2] == "30" for r in rows[1:]))
        elbow = [r for r in rows[1:] if r[3] == "angle" and r[4] == "left_elbow"][0]
        self.assertEqual(elbow[7], f"{c['angles']['left_elbow']['delta_mean']:.2f}")
        self.assertTrue(elbow[8].startswith("delta_rom="))
        sym = [r for r in rows[1:] if r[3] == "symmetry"][0]
        self.assertEqual(sym[8], "")
        sw = [r for r in rows[1:] if r[3] == "sway"][0]
        self.assertEqual(sw[4], "LEFT_HIP")
        self.assertTrue(sw[8].startswith("change_pct="))
        self.assertTrue(text.endswith("\r\n"))

    def test_html_v07_top_joints_csv_playback(self):
        for needle in ("v0.7", 'data-role="topJoints"', "변화 큰 관절 Top 3", "tj-badge",
                       "data-rank='1'", "tj-mark", "topChangedJoints", "topJointsHtml",
                       "report-csv", "CSV 내려받기", "buildReportCsv", "downloadCsvReport",
                       "top_changed_joints", "saksin-motion-diff v0.7", "다음 →", "← 이전",
                       'id="playSpeed"', 'id="playFirstBtn"', 'id="playLastBtn"',
                       'id="playPrevBtn"', 'id="playNextBtn"', "aria-keyshortcuts",
                       "ArrowLeft", "ArrowRight", "stepPair", "jumpPair", "playIntervalMs",
                       "restartPlayTimer", "빠르게 (1초)", "보통 (1.5초)", "느리게 (2.5초)",
                       "아주 느리게 (4초)", "keydown", "isContentEditable", "⏮ 처음", "끝 ⏭"):
            self.assertIn(needle, self.doc)
        self.assertEqual(self.doc.count('data-role="topJoints"'), len(self.reports) + 1)
        self.assertEqual(self.doc.count("report-csv"), len(self.reports) + 1)
        self.assertIn("left_elbow <strong>+14.8°</strong>", self.doc)
        self.assertIn("TOP1", self.doc)
        # 재생 버튼과 속도·이동 버튼이 같은 play-row 안에 있고, 기본 속도는 1.5초
        self.assertLess(self.doc.index('id="playBtn"'), self.doc.index('id="playSpeed"'))
        self.assertLess(self.doc.index('id="playSpeed"'), self.doc.index('id="playFirstBtn"'))
        self.assertIn('<option value="1500" selected>보통 (1.5초)</option>', self.doc)
        # 속도 변경은 타이머를 다시 걸고, 일시정지도 유지된다
        self.assertIn("restartPlayTimer();", self.doc)
        self.assertIn("playIntervalMs()", self.doc)


if __name__ == "__main__":
    unittest.main()
