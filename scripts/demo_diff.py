#!/usr/bin/env python3
"""saksin-motion-diff — CLI demo & standalone HTML summary generator.

Reads `data/sample_sessions.json` (synthetic Day 1 / Day 7 / Day 30 sessions for
Tadasana, Vrksasana and Virabhadrasana II), compares the latest session against
the baseline for each pose, prints a delta-only summary and writes
`docs/index.html` (inline CSS + SVG, zero external requests, zero scores).

v0.4 추가
  · Related Open-Source Demos 바닥글 — 6개 공개 데모 상호 링크
  · 모발일(≤480px) 레이아웃 보정

v0.5 추가
  · 기준(baseline) 안내 콜라우트 + 접기/펼치기 토글 — 왜 절대 점수가 없고
    “어제의 나와 오늘의 나만 비교”하는지 한 줄로 요약
  · 변화량(Δ) 범례 칩 — 증가/감소, 기준 세션/비교 세션 색상 안내

v0.6 추가
  · 관절별 변화량 정렬 토글 — 기본순 / 큰 변화순(|Δ| 내림차순)
  · 변화 임계값 필터 — |Δ| 이상인 관절만 차트에 표시(1°·3°·5° 선택)
  · 비교 구간 자동 재생/일시정지 — 현재 포즈의 비교 쌍을 자동으로 순회

v0.7 추가
  · 변화 큰 상위 관절 하이라이트 — |Δ| 큰 Top 3 배지 요약 줄 + ROM 표 TOP 표시
  · 현재 비교 결과 CSV 내려받기 — JSON 리포트 옆에 CSV 버튼 (UTF-8 BOM)
  · 자동 재생 속도 선택(1·1.5·2.5·4초) + 처음·끝 이동 버튼 + ←/→ 키보드 이동

Usage:
    python3 scripts/demo_diff.py
    python3 scripts/demo_diff.py --input data/sample_sessions.json --output docs/index.html
"""
from __future__ import annotations

import argparse
import csv
import html
import io
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from saksin.metrics import compare_to_baseline, rom_drift, sway_rms, symmetry_ratio  # noqa: E402
from saksin.specs import POSE_SPECS  # noqa: E402

DEFAULT_INPUT = REPO_ROOT / "data" / "sample_sessions.json"
DEFAULT_OUTPUT = REPO_ROOT / "docs" / "index.html"

TRIM_RATIO = 0.1

DEMO_BASE = "https://leeyoungjin-git.github.io/"
SISTER_DEMOS = [
    ("g2b-b2b-kpi-template", "G2B·B2B KPI Dashboard", "주간 KPI·실적 대시보드 템플릿"),
    ("icfr-control-tester", "ICFR Control Tester", "전표 이상치·SoD 내부통제 테스트"),
    ("cognitive-ledger", "Cognitive Ledger", "의사결정 감사로그·인지편향 분석"),
    ("personal-stress-engine", "Personal Stress Engine", "금리·환율·물가 → 현금흐름 스트레스 테스트"),
    ("saksin-motion-diff", "Sākṣin Motion Diff", "프라이버시 우선 모션 델타 라이브러리"),
    ("yoga-pose-check-poc", "Yoga Pose Check PoC", "온디바이스 요가 자세 각도 PoC"),
]


def related_demos_nav(current: str) -> str:
    """모든 공개 데모가 공유하는 'Related Open-Source Demos' 바닥글."""
    items = []
    for slug, name, desc in SISTER_DEMOS:
        cur = ' aria-current="page"' if slug == current else ""
        items.append(
            f'<li><a href="{DEMO_BASE}{slug}/"{cur} title="{html.escape(desc)}">{html.escape(name)}</a></li>'
        )
    return (
        '<nav class="related-demos" aria-label="Related Open-Source Demos">\n'
        '    <p class="rd-title">Related Open-Source Demos</p>\n'
        '    <p class="rd-sub">같은 시리즈의 다른 오픈소스 데모 6종 — 모두 표준 라이브러리만 쓰는 무의존(zero-dependency) 데모입니다.</p>\n'
        '    <ul class="rd-list">' + "".join(items) + '</ul>\n'
        '  </nav>'
    )


class DemoError(Exception):
    """사용자에게 그대로 보여 줄 입력 오류."""


# ---------------------------------------------------------------------------
# 데이터 로딩 & 분석
# ---------------------------------------------------------------------------

def load_sessions(path: Path) -> tuple[dict, list[dict]]:
    if not path.is_file():
        raise DemoError(f"세션 파일을 찾을 수 없습니다: {path}")
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise DemoError(f"세션 JSON 파싱 실패({path}): {exc}") from exc
    sessions = doc.get("sessions") if isinstance(doc, dict) else doc
    if not isinstance(sessions, list) or not sessions:
        raise DemoError(f"세션 데이터가 비어 있거나 리스트가 아닙니다: {path}")
    for i, s in enumerate(sessions):
        if not isinstance(s, dict) or "pose" not in s or "frames" not in s:
            raise DemoError(f"{i}번째 세션에 pose/frames 필드가 없습니다.")
    return (doc.get("meta", {}) if isinstance(doc, dict) else {}), sessions


def build_pose_reports(sessions: list[dict]) -> list[dict]:
    poses = [p for p in POSE_SPECS if any(s["pose"] == p for s in sessions)]
    reports: list[dict] = []
    for pose in poses:
        spec = POSE_SPECS[pose]
        ss = sorted([s for s in sessions if s["pose"] == pose], key=lambda s: s.get("day", 0))
        if len(ss) < 2:
            continue
        base, latest = ss[0], ss[-1]
        mid = ss[1] if len(ss) >= 3 else None
        cmp_latest = compare_to_baseline(base, latest, spec, TRIM_RATIO)
        cmp_mid = compare_to_baseline(base, mid, spec, TRIM_RATIO) if mid else None

        angle_drifts = {
            name: rom_drift(ss, triplet, TRIM_RATIO)
            for name, triplet in spec["angles"].items()
        }
        sway_series = []
        for s in ss:
            lm = spec.get("sway_landmark")
            val = sway_rms(s["frames"], lm, 0.0) if lm else 0.0
            sway_series.append({"session_id": s.get("session_id", ""), "day": s.get("day"),
                                "date": s.get("date", ""), "sway_rms": val})

        sym_series: dict[str, list[dict]] = {}
        for pair, (lk, rk) in spec.get("symmetry_pairs", {}).items():
            series = []
            for s in ss:
                series.append({
                    "day": s.get("day"),
                    "ratio": symmetry_ratio(s["frames"], spec["angles"][lk], spec["angles"][rk], TRIM_RATIO),
                })
            sym_series[pair] = series

        reports.append({
            "pose": pose,
            "name_ko": spec.get("name_ko", pose),
            "name_en": spec.get("name_en", ""),
            "sessions": ss,
            "baseline": base,
            "latest": latest,
            "cmp_latest": cmp_latest,
            "cmp_mid": cmp_mid,
            "angle_drifts": angle_drifts,
            "sway_series": sway_series,
            "symmetry_series": sym_series,
            "primary_angle": next(iter(spec["angles"])),
        })
    return reports


# ---------------------------------------------------------------------------
# 터미널 출력
# ---------------------------------------------------------------------------

def print_report(reports: list[dict], input_path: Path) -> None:
    print("=" * 82)
    print("  sākṣin · motion diff — Day 1 → Day 7 → Day 30 (합성 샘플 세션)")
    print("=" * 82)
    print(f"입력: {input_path.name} | 포즈 {len(reports)}개 · 세션 "
          f"{sum(len(r['sessions']) for r in reports)}개")
    for r in reports:
        c = r["cmp_latest"]
        print(f"\n=== {r['name_ko']} — Day {c['baseline']['day']} ({c['baseline']['date']}) → "
              f"Day {c['current']['day']} ({c['current']['date']}) ===")
        print(f"  {'관절':<20}{'Day 1':>9}{'Day 30':>9}{'변화':>9}{'ROM D1':>9}{'ROM D30':>9}{'ROM 변화':>10}")
        for name, a in c["angles"].items():
            print(f"  {name:<20}{a['baseline_mean']:>9.1f}{a['current_mean']:>9.1f}"
                  f"{a['delta_mean']:>+9.1f}{a['baseline_rom']:>9.1f}{a['current_rom']:>9.1f}"
                  f"{a['delta_rom']:>+10.1f}")
        for pair, s in c["symmetry"].items():
            print(f"  좌우 대칭[{pair}]  {s['baseline']:.3f} → {s['current']:.3f} ({s['delta']:+.3f})")
        if c["sway"]:
            sw = c["sway"]
            print(f"  흔들림(sway RMS, {sw['landmark']})  {sw['baseline']:.5f} → {sw['current']:.5f} "
                  f"({sw['change_pct']:+.1f}%)")


# ---------------------------------------------------------------------------
# SVG helpers
# ---------------------------------------------------------------------------

def esc(v) -> str:
    return html.escape(str(v), quote=True)


def sorted_angle_items(items: list[tuple[str, float]], mode: str = "default") -> list[tuple[str, float]]:
    """관절 각도 변화 목록 정렬 — JS renderPose() 의 정렬과 같은 규칙 (v0.6)."""
    if mode == "abs":
        return sorted(items, key=lambda it: (-abs(it[1]), it[0]))
    return list(items)


def filter_angle_items(items: list[tuple[str, float]], threshold: float = 0.0) -> list[tuple[str, float]]:
    """임계값(°) 미만의 작은 변화 숨기기 — JS renderPose() 와 같은 규칙 (v0.6)."""
    if threshold <= 0:
        return list(items)
    return [it for it in items if abs(it[1]) >= threshold]


def top_changed_joints(angles: dict, n: int = 3) -> list[dict]:
    """v0.7: |Δ 각도| 가 큰 상위 n개 관절 — JS topChangedJoints() 와 같은 규칙."""
    ranked = sorted(angles.items(), key=lambda kv: (-abs(kv[1]["delta_mean"]), kv[0]))
    return [{"name": name, "delta": a["delta_mean"], "delta_rom": a["delta_rom"], "rank": i + 1}
            for i, (name, a) in enumerate(ranked[:n])]


REPORT_CSV_COLUMNS = ["pose", "baseline_day", "current_day", "kind", "item", "baseline", "current", "delta", "extra"]


def build_report_csv(cmp: dict) -> str:
    """v0.7: 현재 비교 결과를 CSV 문자열로 — JS buildReportCsv() 와 같은 열/행 규칙."""
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\r\n")
    w.writerow(REPORT_CSV_COLUMNS)
    pose = cmp.get("pose", "")
    bday = cmp["baseline"]["day"]
    cday = cmp["current"]["day"]
    for name, a in cmp["angles"].items():
        w.writerow([pose, bday, cday, "angle", name,
                    f"{a['baseline_mean']:.2f}", f"{a['current_mean']:.2f}", f"{a['delta_mean']:.2f}",
                    f"delta_rom={a['delta_rom']:.2f}"])
    for pair, s in cmp["symmetry"].items():
        w.writerow([pose, bday, cday, "symmetry", pair,
                    f"{s['baseline']:.4f}", f"{s['current']:.4f}", f"{s['delta']:.4f}", ""])
    if cmp.get("sway"):
        sw = cmp["sway"]
        w.writerow([pose, bday, cday, "sway", sw.get("landmark", ""),
                    f"{sw['baseline']:.5f}", f"{sw['current']:.5f}", f"{sw['delta']:.5f}",
                    f"change_pct={sw['change_pct']:.2f}"])
    return buf.getvalue()


def _nice_ceiling(v: float) -> float:
    if v <= 0:
        return 1.0
    import math
    exp = math.floor(math.log10(v))
    for m in (1, 2, 2.5, 5, 10):
        if v <= m * 10 ** exp:
            return m * 10 ** exp
    return 10 ** (exp + 1)


def svg_delta_bars(items: list[tuple[str, float]], width: int = 600) -> str:
    """Diverging horizontal bars for joint-angle change (degrees)."""
    if not items:
        return ""
    row_h = 30
    ml, mr, mt, mb = 150, 64, 16, 12
    height = mt + mb + row_h * len(items)
    pw = width - ml - mr
    max_abs = max(abs(v) for _, v in items) or 1.0
    scale_max = _nice_ceiling(max_abs)
    zero_x = ml + pw / 2.0

    out = [f'<svg viewBox="0 0 {width} {height}" width="100%" role="img" '
           f'aria-label="관절 각도 변화" xmlns="http://www.w3.org/2000/svg">']
    out.append(f'<line x1="{zero_x:.1f}" y1="{mt}" x2="{zero_x:.1f}" y2="{height - mb}" stroke="#cbd5e1" stroke-width="1.5"/>')
    for i, (label, val) in enumerate(items):
        y = mt + i * row_h
        bw = pw / 2.0 * min(abs(val), scale_max) / scale_max
        color = "#0d9488" if val >= 0 else "#f79009"
        x = zero_x if val >= 0 else zero_x - bw
        out.append(f'<text x="{ml - 10}" y="{y + 19}" text-anchor="end" font-size="12" fill="#344054">{esc(label)}</text>')
        out.append(f'<rect x="{x:.1f}" y="{y + 6}" width="{max(bw, 1.5):.1f}" height="16" rx="3" fill="{color}"/>')
        tx = (x + max(bw, 1.5) + 6) if val >= 0 else (x - 6)
        anchor = "start" if val >= 0 else "end"
        out.append(f'<text x="{tx:.1f}" y="{y + 19}" text-anchor="{anchor}" font-size="11.5" font-weight="700" '
                   f'fill="#344054">{val:+.1f}°</text>')
    out.append(f'<text x="{zero_x:.1f}" y="{height - 1}" text-anchor="middle" font-size="10.5" fill="#98a2b3">0°  (← 감소 · 증가 →)</text>')
    out.append("</svg>")
    return "".join(out)


def svg_tri_bars(labels: list[str], series_by_day: list[dict], value_key: str,
                 width: int = 600, color: str = "#4f46e5", fmt: str = "{:.4f}") -> str:
    """Vertical bars for Day 1 / Day 7 / Day 30 (sway RMS or ROM)."""
    n = len(series_by_day)
    if n == 0:
        return ""
    ml, mr, mt, mb = 46, 14, 22, 40
    height = 210
    pw, ph = width - ml - mr, height - mt - mb
    vmax = _nice_ceiling(max(s[value_key] for s in series_by_day) * 1.08)
    out = [f'<svg viewBox="0 0 {width} {height}" width="100%" role="img" '
           f'aria-label="{esc(value_key)} 비교" xmlns="http://www.w3.org/2000/svg">']
    for i in range(4):
        val = vmax * i / 3
        y = mt + ph - ph * i / 3
        out.append(f'<line x1="{ml}" y1="{y:.1f}" x2="{width - mr}" y2="{y:.1f}" stroke="#eef0f3" stroke-width="1"/>')
        out.append(f'<text x="{ml - 8}" y="{y + 4:.1f}" text-anchor="end" font-size="10" fill="#667085">{esc(fmt.format(val))}</text>')
    gw = pw / n
    bw = min(64.0, gw * 0.5)
    for i, s in enumerate(series_by_day):
        cx = ml + gw * i + gw / 2
        h = ph * s[value_key] / vmax
        y = mt + ph - h
        col = color if i == n - 1 else "#a5b4fc"
        out.append(f'<rect x="{cx - bw / 2:.1f}" y="{y:.1f}" width="{bw:.1f}" height="{max(h, 1):.1f}" rx="4" fill="{col}"/>')
        out.append(f'<text x="{cx:.1f}" y="{y - 6:.1f}" text-anchor="middle" font-size="11" font-weight="700" fill="#344054">{esc(fmt.format(s[value_key]))}</text>')
        out.append(f'<text x="{cx:.1f}" y="{height - mb + 20}" text-anchor="middle" font-size="11" fill="#475467">Day {esc(s["day"])}</text>')
        if s.get("date"):
            out.append(f'<text x="{cx:.1f}" y="{height - mb + 34}" text-anchor="middle" font-size="9.5" fill="#98a2b3">{esc(s["date"])}</text>')
    out.append("</svg>")
    return "".join(out)


def svg_symmetry_bars(pairs: dict[str, dict]) -> str:
    """Baseline vs current symmetry ratio bars (0..1; 1.0 = perfectly symmetric)."""
    items = list(pairs.items())
    if not items:
        return ""
    row_h = 40
    ml, mr, mt, mb = 126, 60, 16, 30
    width, height = 600, mt + mb + row_h * len(items)
    pw = width - ml - mr
    out = [f'<svg viewBox="0 0 {width} {height}" width="100%" role="img" '
           f'aria-label="좌우 대칭 비율" xmlns="http://www.w3.org/2000/svg">']
    for g in (0, 0.5, 1.0):
        x = ml + pw * g
        out.append(f'<line x1="{x:.1f}" y1="{mt - 4}" x2="{x:.1f}" y2="{height - mb}" stroke="#e4e7ec" stroke-width="1"/>')
        out.append(f'<text x="{x:.1f}" y="{height - mb + 16}" text-anchor="middle" font-size="10.5" fill="#667085">{g:.1f}</text>')
    for i, (pair, s) in enumerate(items):
        y = mt + i * row_h
        out.append(f'<text x="{ml - 10}" y="{y + 23}" text-anchor="end" font-size="12" fill="#344054">{esc(pair)}</text>')
        for j, (label, val, col) in enumerate((("Day 1", s["baseline"], "#a5b4fc"), ("최근", s["current"], "#0d9488"))):
            bw = pw * max(0.0, min(1.0, val))
            yy = y + 4 + j * 14
            out.append(f'<rect x="{ml}" y="{yy}" width="{max(bw, 1):.1f}" height="11" rx="3" fill="{col}"/>')
            out.append(f'<text x="{ml + max(bw, 1) + 6:.1f}" y="{yy + 10}" font-size="10" font-weight="700" fill="#344054">{val:.3f}</text>')
        out.append(f'<text x="{width - mr + 4}" y="{y + 24}" font-size="11.5" font-weight="700" '
                   f'fill="{"#067647" if s["delta"] >= 0 else "#b54708"}">{s["delta"]:+.3f}</text>')
    out.append("</svg>")
    return "".join(out)


# ---------------------------------------------------------------------------
# HTML
# ---------------------------------------------------------------------------

CSS = """
*{box-sizing:border-box}
body{margin:0;font-family:"Pretendard","Apple SD Gothic Neo","Malgun Gothic","Noto Sans KR",system-ui,-apple-system,"Segoe UI",sans-serif;background:#f6f7fb;color:#101828;line-height:1.5}
.top{background:linear-gradient(135deg,#1e1b4b 0%,#312e81 50%,#0d9488 100%);color:#fff;padding:32px 0 28px}
.wrap{width:min(1120px,94vw);margin:0 auto}
.eyebrow{margin:0 0 6px;font-size:12px;letter-spacing:.08em;text-transform:uppercase;color:#99f6e4;font-weight:600}
.top h1{margin:0;font-size:27px;letter-spacing:-.01em}
.top .lead{margin:8px 0 0;color:#c7d2fe;font-size:13.5px;max-width:780px}
.tag{display:inline-block;padding:2px 9px;border-radius:999px;background:rgba(255,255,255,.16);border:1px solid rgba(255,255,255,.3);font-size:11px;font-weight:700;margin-left:6px;vertical-align:middle}
main{padding:22px 0 48px;display:flex;flex-direction:column;gap:16px}
.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:12px}
.card{background:#fff;border:1px solid #e4e7ec;border-radius:14px;padding:15px 17px;box-shadow:0 1px 2px rgba(16,24,40,.04)}
.card .label{margin:0;font-size:11.5px;color:#667085;font-weight:600}
.card .value{margin:5px 0 2px;font-size:23px;font-weight:700;letter-spacing:-.02em}
.card .sub{margin:0;font-size:11.5px;color:#667085}
.panel{background:#fff;border:1px solid #e4e7ec;border-radius:16px;padding:20px 22px;box-shadow:0 1px 2px rgba(16,24,40,.04)}
.panel h2{margin:0 0 4px;font-size:18px;letter-spacing:-.01em}
.panel .sub{margin:0 0 12px;font-size:12.5px;color:#667085}
.grid2{display:grid;grid-template-columns:1fr 1fr;gap:16px}
@media (max-width:880px){.grid2{grid-template-columns:1fr}}
.chart-title{margin:14px 0 4px;font-size:13px;font-weight:700;color:#344054}
.chart-sub{margin:0 0 4px;font-size:11.5px;color:#667085}
.table-wrap{overflow-x:auto;margin-top:6px}
table{width:100%;border-collapse:collapse;font-size:13px;font-variant-numeric:tabular-nums}
th,td{padding:8px 10px;border-bottom:1px solid #eaecf0;text-align:left;vertical-align:top}
th{font-size:12px;color:#667085;font-weight:600;background:#f9fafb;white-space:nowrap}
th.amount,td.amount{text-align:right;white-space:nowrap}
td.nowrap{white-space:nowrap}
.pos{color:#067647;font-weight:700}
.neg{color:#b54708;font-weight:700}
.note{margin:8px 0 0;font-size:12px;color:#667085}
blockquote.philosophy{margin:0;padding:12px 16px;border-left:3px solid #0d9488;background:#f0fdfa;border-radius:0 10px 10px 0;font-size:13px;color:#134e4a}
footer{color:#667085;font-size:12px}
code{background:#f2f4f7;border-radius:4px;padding:1px 5px;font-size:12px}

.pose-tabs{display:flex;flex-wrap:wrap;gap:8px;margin-top:10px}
.pose-tab{border:1px solid #d0d5dd;background:#fff;color:#344054;border-radius:12px;padding:8px 14px;font-size:13px;font-weight:700;cursor:pointer;display:flex;flex-direction:column;align-items:flex-start;gap:2px}
.pose-tab .en{font-size:10.5px;font-weight:500;color:#98a2b3}
.pose-tab:hover{border-color:#0d9488;color:#0d9488}
.pose-tab.active{background:#0d9488;border-color:#0d9488;color:#fff}
.pose-tab.active .en{color:#ccfbf1}
.panel-head{display:flex;justify-content:space-between;align-items:flex-start;gap:12px;flex-wrap:wrap}
.panel-head h2{margin:0}
.cmp-row{display:flex;flex-wrap:wrap;align-items:center;gap:8px;margin:10px 0 4px}
.cmp-chips{display:inline-flex;flex-wrap:wrap;gap:6px}
.cmp-chip{border:1px solid #d0d5dd;background:#fff;color:#344054;border-radius:999px;padding:4px 12px;font-size:12px;font-weight:600;cursor:pointer}
.cmp-chip:hover{border-color:#4f46e5;color:#4f46e5}
.cmp-chip.active{background:#4f46e5;border-color:#4f46e5;color:#fff}
.btn{border:1px solid #0d9488;background:#0d9488;color:#fff;border-radius:10px;padding:8px 14px;font-size:12.5px;font-weight:600;cursor:pointer}
.btn:hover{filter:brightness(1.05)}
.tb-label{font-size:12px;font-weight:700;color:#667085}
.baseline-note{border:1px solid #99f6e4;background:#f0fdfa;border-radius:14px;padding:12px 16px}
.baseline-note .bn-toggle{display:flex;width:100%;align-items:center;justify-content:space-between;gap:10px;border:none;background:none;padding:0;font-size:13.5px;font-weight:700;color:#115e59;cursor:pointer;text-align:left;font-family:inherit}
.baseline-note .bn-chev{display:inline-block;transition:transform .15s;font-size:12px;color:#0d9488}
.baseline-note.collapsed .bn-chev{transform:rotate(-90deg)}
.baseline-note .bn-body{margin-top:8px;font-size:12.5px;color:#134e4a}
.baseline-note .bn-body p{margin:0 0 6px}
.baseline-note .bn-body ul{margin:0;padding-left:18px}
.delta-legend{display:flex;flex-wrap:wrap;gap:6px;margin:8px 0 2px}
.dl-chip{display:inline-flex;align-items:center;gap:5px;border:1px solid #e4e7ec;background:#fff;border-radius:999px;padding:2px 10px;font-size:11px;font-weight:700;color:#475467}
.dl-chip i{display:inline-block;width:10px;height:10px;border-radius:3px}
.dl-chip.pos i{background:#0d9488}
.dl-chip.neg i{background:#f79009}
.dl-chip.base i{background:#a5b4fc}
.dl-chip.cur i{background:#0d9488}
.sort-row{display:flex;flex-wrap:wrap;align-items:center;gap:6px;margin:2px 0 6px}
.sort-btn{border:1px solid #d0d5dd;background:#fff;color:#344054;border-radius:999px;padding:3px 10px;font-size:11.5px;font-weight:700;cursor:pointer;font-family:inherit}
.sort-btn:hover{border-color:#0d9488;color:#0d9488}
.sort-btn.active{background:#0d9488;border-color:#0d9488;color:#fff}
.threshold-select{padding:4px 8px;border:1px solid #d0d5dd;border-radius:8px;font-size:11.5px;background:#fff;color:#101828;font-family:inherit}
.threshold-note{font-size:11.5px;color:#667085}
.play-row{display:flex;flex-wrap:wrap;align-items:center;gap:8px;margin-top:10px}
.play-status{font-size:12px;color:#0f766e}
.dim-row td{opacity:.45}
.empty-delta{padding:14px 10px;border:1px dashed #d0d5dd;border-radius:10px;color:#667085;font-size:12.5px;text-align:center}
.dl-group{display:flex;gap:6px;flex-wrap:wrap}
.btn.ghost{background:#fff;color:#0d9488;border-color:#0d9488}
.top-joints{display:flex;flex-wrap:wrap;gap:6px;align-items:center;margin:8px 0 2px}
.tj-label{font-size:11.5px;font-weight:700;color:#475467}
.tj-badge{display:inline-flex;align-items:center;gap:5px;border:1px solid #99f6e4;background:#f0fdfa;border-radius:999px;padding:2px 10px;font-size:11.5px;font-weight:600;color:#134e4a}
.tj-rank{background:#0d9488;color:#fff;border-radius:999px;padding:0 6px;font-size:10px;font-weight:700}
.tj-mark{display:inline-block;margin-left:4px;padding:0 5px;border-radius:999px;background:#ccfbf1;color:#0f766e;font-size:9.5px;font-weight:700;vertical-align:middle}
.play-speed{display:inline-flex;align-items:center;gap:6px;font-size:11.5px;font-weight:700;color:#475467}
.related-demos{margin:4px 0 0;padding:14px 16px;border:1px solid #e4e7ec;border-radius:14px;background:#fff}
.related-demos .rd-title{margin:0;font-size:11px;font-weight:700;letter-spacing:.08em;text-transform:uppercase;color:#667085}
.related-demos .rd-sub{margin:4px 0 10px;font-size:12px;color:#667085}
.related-demos .rd-list{list-style:none;margin:0;padding:0;display:flex;flex-wrap:wrap;gap:6px}
.related-demos a{display:inline-block;text-decoration:none;color:#344054;border:1px solid #e4e7ec;border-radius:999px;padding:5px 11px;font-size:12px;font-weight:600;line-height:1.35}
.related-demos a:hover{border-color:#475467;color:#101828}
.related-demos a[aria-current="page"]{background:#101828;border-color:#101828;color:#fff}
@media (max-width:480px){.top h1{font-size:22px}.panel{padding:16px 14px}.card .value{font-size:21px}.pose-tab{padding:7px 11px;font-size:12.5px}.btn{padding:7px 11px;font-size:12px}}
@media (max-width:420px){.related-demos{padding:12px}.related-demos .rd-sub{font-size:11.5px}.related-demos a{font-size:11.5px;padding:4px 9px}}
@media print{body{background:#fff}.top{background:#fff;color:#101828;padding:14px 0 10px;border-bottom:2px solid #101828}.top .eyebrow,.top .lead{color:#475467}.related-demos{display:none!important}.panel,.card{box-shadow:none;border-color:#98a2b3;break-inside:avoid}main{padding:12px 0}.table-wrap{overflow:visible}}
"""

SK_JS = r"""
(function () {
  "use strict";
  var DATA = JSON.parse(document.getElementById("saksinData").textContent);
  var state = { pose: DATA.poses.length ? DATA.poses[0].pose : null, cmp: {}, sort: {}, threshold: {}, playing: false };
  var $ = function (id) { return document.getElementById(id); };

  function esc(v) {
    return String(v === null || v === undefined ? "" : v).replace(/[&<>"']/g, function (c) {
      return {"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c];
    });
  }
  function niceCeiling(v) {
    if (v <= 0) return 1.0;
    var exp = Math.floor(Math.log10(v));
    var muls = [1, 2, 2.5, 5, 10];
    for (var i = 0; i < muls.length; i++) {
      if (v <= muls[i] * Math.pow(10, exp)) return muls[i] * Math.pow(10, exp);
    }
    return Math.pow(10, exp + 1);
  }
  function poseData(key) {
    for (var i = 0; i < DATA.poses.length; i++) if (DATA.poses[i].pose === key) return DATA.poses[i];
    return null;
  }

  // ---------- 비교 (Python compare_to_baseline 과 같은 정의의 델타) ----------
  function compare(p, bi, ci) {
    var b = p.days[bi], c = p.days[ci];
    var angles = {}, symmetry = {};
    p.angles.forEach(function (name) {
      var ab = b.angles[name], ac = c.angles[name];
      angles[name] = {
        baseline_mean: ab.mean, current_mean: ac.mean, delta_mean: ac.mean - ab.mean,
        baseline_rom: ab.rom, current_rom: ac.rom, delta_rom: ac.rom - ab.rom
      };
    });
    p.pairs.forEach(function (pair) {
      var sb = b.symmetry[pair], sc = c.symmetry[pair];
      symmetry[pair] = {baseline: sb, current: sc, delta: sc - sb};
    });
    var sway = null;
    if (p.sway_landmark) {
      var bs = b.sway, cs = c.sway;
      sway = {
        landmark: p.sway_landmark, baseline: bs, current: cs, delta: cs - bs,
        change_pct: bs > 0 ? (cs - bs) / bs * 100.0 : 0.0
      };
    }
    return {
      pose: p.pose, name_ko: p.name_ko, name_en: p.name_en,
      baseline: {session_id: b.session_id, day: b.day, date: b.date},
      current: {session_id: c.session_id, day: c.day, date: c.date},
      day_span: (c.day || 0) - (b.day || 0),
      angles: angles, symmetry: symmetry, sway: sway
    };
  }

  // ---------- SVG (Python 렌더와 동일 모양) ----------
  function svgDeltaBars(items) {
    if (!items.length) return "";
    var width = 600, rowH = 30, ml = 150, mr = 64, mt = 16, mb = 12;
    var height = mt + mb + rowH * items.length;
    var pw = width - ml - mr;
    var maxAbs = 0;
    items.forEach(function (it) { if (Math.abs(it[1]) > maxAbs) maxAbs = Math.abs(it[1]); });
    var scaleMax = niceCeiling(maxAbs || 1.0);
    var zeroX = ml + pw / 2.0;
    var out = ['<svg viewBox="0 0 ' + width + " " + height + '" width="100%" role="img" ' +
      'aria-label="관절 각도 변화" xmlns="http://www.w3.org/2000/svg">'];
    out.push('<line x1="' + zeroX.toFixed(1) + '" y1="' + mt + '" x2="' + zeroX.toFixed(1) + '" y2="' + (height - mb) + '" stroke="#cbd5e1" stroke-width="1.5"/>');
    items.forEach(function (it, i) {
      var label = it[0], val = it[1];
      var y = mt + i * rowH;
      var bw = pw / 2.0 * Math.min(Math.abs(val), scaleMax) / scaleMax;
      var color = val >= 0 ? "#0d9488" : "#f79009";
      var x = val >= 0 ? zeroX : zeroX - bw;
      out.push('<text x="' + (ml - 10) + '" y="' + (y + 19) + '" text-anchor="end" font-size="12" fill="#344054">' + esc(label) + "</text>");
      out.push('<rect x="' + x.toFixed(1) + '" y="' + (y + 6) + '" width="' + Math.max(bw, 1.5).toFixed(1) + '" height="16" rx="3" fill="' + color + '"/>');
      var tx = val >= 0 ? (x + Math.max(bw, 1.5) + 6) : (x - 6);
      var anchor = val >= 0 ? "start" : "end";
      out.push('<text x="' + tx.toFixed(1) + '" y="' + (y + 19) + '" text-anchor="' + anchor + '" font-size="11.5" font-weight="700" fill="#344054">' +
        (val >= 0 ? "+" : "") + val.toFixed(1) + "°</text>");
    });
    out.push('<text x="' + zeroX.toFixed(1) + '" y="' + (height - 1) + '" text-anchor="middle" font-size="10.5" fill="#98a2b3">0°  (← 감소 · 증가 →)</text>');
    out.push("</svg>");
    return out.join("");
  }

  function svgTriBars(series, valueKey, fmt) {
    var n = series.length;
    if (!n) return "";
    var width = 600, height = 210, ml = 46, mr = 14, mt = 22, mb = 40;
    var pw = width - ml - mr, ph = height - mt - mb;
    var maxV = 0;
    series.forEach(function (s) { if (s[valueKey] > maxV) maxV = s[valueKey]; });
    var vmax = niceCeiling(maxV * 1.08);
    var out = ['<svg viewBox="0 0 ' + width + " " + height + '" width="100%" role="img" ' +
      'aria-label="' + esc(valueKey) + ' 비교" xmlns="http://www.w3.org/2000/svg">'];
    for (var i = 0; i < 4; i++) {
      var val = vmax * i / 3, y = mt + ph - ph * i / 3;
      out.push('<line x1="' + ml + '" y1="' + y.toFixed(1) + '" x2="' + (width - mr) + '" y2="' + y.toFixed(1) + '" stroke="#eef0f3" stroke-width="1"/>');
      out.push('<text x="' + (ml - 8) + '" y="' + (y + 4).toFixed(1) + '" text-anchor="end" font-size="10" fill="#667085">' + esc(fmt(val)) + "</text>");
    }
    var gw = pw / n, bw = Math.min(64.0, gw * 0.5);
    series.forEach(function (s, idx) {
      var cx = ml + gw * idx + gw / 2;
      var h = ph * s[valueKey] / vmax;
      var yy = mt + ph - h;
      var col = s.highlight ? "#0d9488" : "#a5b4fc";
      out.push('<rect x="' + (cx - bw / 2).toFixed(1) + '" y="' + yy.toFixed(1) + '" width="' + bw.toFixed(1) + '" height="' + Math.max(h, 1).toFixed(1) + '" rx="4" fill="' + col + '"/>');
      out.push('<text x="' + cx.toFixed(1) + '" y="' + (yy - 6).toFixed(1) + '" text-anchor="middle" font-size="11" font-weight="700" fill="#344054">' + esc(fmt(s[valueKey])) + "</text>");
      out.push('<text x="' + cx.toFixed(1) + '" y="' + (height - mb + 20) + '" text-anchor="middle" font-size="11" fill="#475467">Day ' + esc(s.day) + "</text>");
      if (s.date) out.push('<text x="' + cx.toFixed(1) + '" y="' + (height - mb + 34) + '" text-anchor="middle" font-size="9.5" fill="#98a2b3">' + esc(s.date) + "</text>");
    });
    out.push("</svg>");
    return out.join("");
  }

  function svgSymmetryBars(pairs, baseDay, curDay) {
    var keys = Object.keys(pairs);
    if (!keys.length) return "";
    var rowH = 40, ml = 126, mr = 60, mt = 16, mb = 30, width = 600;
    var height = mt + mb + rowH * keys.length;
    var pw = width - ml - mr;
    var out = ['<svg viewBox="0 0 ' + width + " " + height + '" width="100%" role="img" ' +
      'aria-label="좌우 대칭 비율" xmlns="http://www.w3.org/2000/svg">'];
    [0, 0.5, 1.0].forEach(function (g) {
      var x = ml + pw * g;
      out.push('<line x1="' + x.toFixed(1) + '" y1="' + (mt - 4) + '" x2="' + x.toFixed(1) + '" y2="' + (height - mb) + '" stroke="#e4e7ec" stroke-width="1"/>');
      out.push('<text x="' + x.toFixed(1) + '" y="' + (height - mb + 16) + '" text-anchor="middle" font-size="10.5" fill="#667085">' + g.toFixed(1) + "</text>");
    });
    keys.forEach(function (pair, i) {
      var s = pairs[pair], y = mt + i * rowH;
      out.push('<text x="' + (ml - 10) + '" y="' + (y + 23) + '" text-anchor="end" font-size="12" fill="#344054">' + esc(pair) + "</text>");
      [["Day " + baseDay, s.baseline, "#a5b4fc"], ["Day " + curDay, s.current, "#0d9488"]].forEach(function (row, j) {
        var val = row[1];
        var bw = pw * Math.max(0.0, Math.min(1.0, val));
        var yy = y + 4 + j * 14;
        out.push('<rect x="' + ml + '" y="' + yy + '" width="' + Math.max(bw, 1).toFixed(1) + '" height="11" rx="3" fill="' + row[2] + '"/>');
        out.push('<text x="' + (ml + Math.max(bw, 1) + 6).toFixed(1) + '" y="' + (yy + 10) + '" font-size="10" font-weight="700" fill="#344054">' + val.toFixed(3) + "</text>");
      });
      out.push('<text x="' + (width - mr + 4) + '" y="' + (y + 24) + '" font-size="11.5" font-weight="700" fill="' + (s.delta >= 0 ? "#067647" : "#b54708") + '">' +
        (s.delta >= 0 ? "+" : "") + s.delta.toFixed(3) + "</text>");
    });
    out.push("</svg>");
    return out.join("");
  }

  function romTable(p, cmp, threshold, top) {
    threshold = threshold || 0;
    var rankOf = {};
    (top || []).forEach(function (t) { rankOf[t.name] = t.rank; });
    var html = "<div class='table-wrap'><table><thead><tr><th>관절</th>";
    p.days.forEach(function (d) {
      html += "<th class='amount'>Day " + esc(d.day) + " · " + esc(d.date) + "</th>";
    });
    html += "<th class='amount'>각도 변화<br>(Day " + esc(cmp.baseline.day) + "→" + esc(cmp.current.day) + ")</th>" +
      "<th class='amount'>ROM 변화<br>(Day " + esc(cmp.baseline.day) + "→" + esc(cmp.current.day) + ")</th></tr></thead><tbody>";
    p.angles.forEach(function (name) {
      var ca = cmp.angles[name];
      var dim = (threshold > 0 && Math.abs(ca.delta_mean) < threshold) ? " class='dim-row'" : "";
      html += "<tr" + dim + "><td class='nowrap'><strong>" + esc(name) + "</strong>" +
        (rankOf[name] ? " <span class='tj-mark' title='변화 큰 관절 Top " + rankOf[name] + "'>TOP" + rankOf[name] + "</span>" : "") + "</td>";
      p.days.forEach(function (d) {
        var a = d.angles[name];
        html += "<td class='amount'>" + a.mean.toFixed(1) + "°<br><span style='color:#667085;font-size:11px'>ROM " + a.rom.toFixed(1) + "°</span></td>";
      });
      html += "<td class='amount " + (ca.delta_mean >= 0 ? "pos" : "neg") + "'>" + (ca.delta_mean >= 0 ? "+" : "") + ca.delta_mean.toFixed(1) + "°</td>" +
        "<td class='amount " + (ca.delta_rom <= 0 ? "pos" : "neg") + "'>" + (ca.delta_rom >= 0 ? "+" : "") + ca.delta_rom.toFixed(1) + "°</td></tr>";
    });
    html += "</tbody></table></div>";
    return html;
  }

  // ---------- v0.6 정렬 토글 · 임계값 필터 ----------
  function sortedAngleItems(items, mode) {
    var out = items.slice();
    if (mode === "abs") {
      out.sort(function (a, b) { return (Math.abs(b[1]) - Math.abs(a[1])) || (a[0] < b[0] ? -1 : (a[0] > b[0] ? 1 : 0)); });
    }
    return out;
  }
  function filterAngleItems(items, threshold) {
    if (!threshold || threshold <= 0) return items.slice();
    return items.filter(function (it) { return Math.abs(it[1]) >= threshold; });
  }

  // ---------- v0.7 변화 큰 상위 관절 · CSV 내려받기 ----------
  function topChangedJoints(angles, n) {
    n = n || 3;
    var names = Object.keys(angles);
    names.sort(function (a, b) {
      var d = Math.abs(angles[b].delta_mean) - Math.abs(angles[a].delta_mean);
      return d || (a < b ? -1 : (a > b ? 1 : 0));
    });
    return names.slice(0, n).map(function (name, i) {
      return {name: name, delta: angles[name].delta_mean, delta_rom: angles[name].delta_rom, rank: i + 1};
    });
  }
  function topJointsHtml(top) {
    if (!top || !top.length) return "";
    return "<span class='tj-label'>변화 큰 관절 Top " + top.length + "</span> " + top.map(function (t) {
      return "<span class='tj-badge' data-rank='" + t.rank + "'><span class='tj-rank'>TOP" + t.rank + "</span>" + esc(t.name) +
        " <strong>" + (t.delta >= 0 ? "+" : "") + t.delta.toFixed(1) + "°</strong></span>";
    }).join(" ");
  }
  function csvCell(v) {
    var s = String(v === null || v === undefined ? "" : v);
    return /[",\r\n]/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s;
  }
  function buildReportCsv(cmp) {
    var cols = ["pose", "baseline_day", "current_day", "kind", "item", "baseline", "current", "delta", "extra"];
    var lines = [cols.join(",")];
    function row(arr) { lines.push(arr.map(csvCell).join(",")); }
    var bday = cmp.baseline.day, cday = cmp.current.day;
    Object.keys(cmp.angles).forEach(function (name) {
      var a = cmp.angles[name];
      row([cmp.pose, bday, cday, "angle", name, a.baseline_mean.toFixed(2), a.current_mean.toFixed(2),
        a.delta_mean.toFixed(2), "delta_rom=" + a.delta_rom.toFixed(2)]);
    });
    Object.keys(cmp.symmetry).forEach(function (pair) {
      var s = cmp.symmetry[pair];
      row([cmp.pose, bday, cday, "symmetry", pair, s.baseline.toFixed(4), s.current.toFixed(4), s.delta.toFixed(4), ""]);
    });
    if (cmp.sway) {
      var sw = cmp.sway;
      row([cmp.pose, bday, cday, "sway", sw.landmark || "", sw.baseline.toFixed(5), sw.current.toFixed(5),
        sw.delta.toFixed(5), "change_pct=" + sw.change_pct.toFixed(2)]);
    }
    return lines.join("\r\n") + "\r\n";
  }
  function downloadCsvReport(key) {
    var p = poseData(key);
    if (!p) return;
    var idx = currentCmpIndices(p);
    var cmp = compare(p, idx.bi, idx.ci);
    var blob = new Blob(["\ufeff" + buildReportCsv(cmp)], {type: "text/csv;charset=utf-8"});
    var url = URL.createObjectURL(blob);
    var a = document.createElement("a");
    a.href = url;
    a.download = "saksin_report_" + cmp.pose + "_day" + cmp.baseline.day + "-day" + cmp.current.day + ".csv";
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    setTimeout(function () { URL.revokeObjectURL(url); }, 1000);
  }

  // ---------- 렌더 ----------
  function currentCmpIndices(p) {
    var saved = state.cmp[p.pose];
    var n = p.days.length;
    if (saved && saved.bi < n && saved.ci < n && saved.bi !== saved.ci) return saved;
    return {bi: 0, ci: n - 1};
  }

  function renderPose(key) {
    var p = poseData(key);
    if (!p) return;
    var panel = document.querySelector('.pose-panel[data-pose="' + key + '"]');
    if (!panel) return;
    var idx = currentCmpIndices(p);
    var cmp = compare(p, idx.bi, idx.ci);
    state.cmp[key] = idx;

    var chips = "";
    for (var bi = 0; bi < p.days.length; bi++) {
      for (var ci = 0; ci < p.days.length; ci++) {
        if (bi === ci) continue;
        var active = (bi === idx.bi && ci === idx.ci) ? " active" : "";
        chips += '<button type="button" class="cmp-chip' + active + '" data-bi="' + bi + '" data-ci="' + ci + '">Day ' +
          p.days[bi].day + " → Day " + p.days[ci].day + "</button>";
      }
    }
    panel.querySelector('[data-role="chips"]').innerHTML = chips;
    panel.querySelector('[data-role="subtitle"]').textContent =
      "Day " + cmp.baseline.day + " (" + cmp.baseline.date + ") → Day " + cmp.current.day + " (" + cmp.current.date + ") · 변화량(Δ)만 표시 · 좋고 나쁨 없이 어제의 나와의 차이만 봅니다";

    var sortMode = state.sort[key] || "default";
    var threshold = state.threshold[key] || 0;
    var allAngleItems = p.angles.map(function (name) { return [name, cmp.angles[name].delta_mean]; });
    var angleItems = filterAngleItems(sortedAngleItems(allAngleItems, sortMode), threshold);
    var deltaEl = panel.querySelector('[data-role="delta"]');
    if (angleItems.length) {
      deltaEl.innerHTML = svgDeltaBars(angleItems);
    } else {
      deltaEl.innerHTML = "<div class='empty-delta'>|Δ| ≥ " + threshold + "° 인 관절이 없습니다 — 임계값을 낮춰 보세요.</div>";
    }
    var sortWrap = panel.querySelector('[data-role="deltaSort"]');
    if (sortWrap) {
      Array.prototype.forEach.call(sortWrap.querySelectorAll("button.sort-btn"), function (b) {
        var on = b.getAttribute("data-sort") === sortMode;
        b.classList.toggle("active", on);
        b.setAttribute("aria-pressed", on ? "true" : "false");
      });
    }
    var threshSel = panel.querySelector('[data-role="deltaThreshold"]');
    if (threshSel) threshSel.value = String(threshold);
    var threshNote = panel.querySelector('[data-role="thresholdNote"]');
    if (threshNote) {
      threshNote.textContent = threshold > 0
        ? "변화 임계값 |Δ| ≥ " + threshold + "° — 그보다 작은 관절 변화는 차트에서 숨기고 표에서는 흐리게 표시합니다 (" + allAngleItems.length + "개 중 " + angleItems.length + "개)."
        : "변화 임계값: 전체 표시 — 임계값을 올리면 작은 노이즈를 숨길 수 있습니다. 정렬: " + (sortMode === "abs" ? "큰 변화순" : "기본순");
    }

    var swaySeries = p.days.map(function (d, i) {
      return {day: d.day, date: d.date, sway_rms: d.sway, highlight: (i === idx.ci || i === idx.bi)};
    });
    panel.querySelector('[data-role="sway"]').innerHTML =
      svgTriBars(swaySeries, "sway_rms", function (v) { return v.toFixed(4); });
    panel.querySelector('[data-role="sway-note"]').textContent =
      "흔들림(sway RMS) · " + (cmp.sway ? cmp.sway.landmark : "—") + " · " +
      (cmp.sway ? ("Day " + cmp.baseline.day + " " + cmp.sway.baseline.toFixed(4) + " → Day " + cmp.current.day + " " + cmp.sway.current.toFixed(4) + " (" + (cmp.sway.change_pct >= 0 ? "+" : "") + cmp.sway.change_pct.toFixed(1) + "%)") : "측정 안 함");

    panel.querySelector('[data-role="sym"]').innerHTML = svgSymmetryBars(cmp.symmetry, cmp.baseline.day, cmp.current.day);
    var top = topChangedJoints(cmp.angles, 3);
    var topEl = panel.querySelector('[data-role="topJoints"]');
    if (topEl) topEl.innerHTML = topJointsHtml(top);
    panel.querySelector('[data-role="romtable"]').innerHTML = romTable(p, cmp, threshold, top);
  }

  function showPose(key) {
    state.pose = key;
    Array.prototype.forEach.call(document.querySelectorAll(".pose-panel"), function (el) {
      el.style.display = el.getAttribute("data-pose") === key ? "" : "none";
    });
    Array.prototype.forEach.call(document.querySelectorAll("#poseTabs .pose-tab"), function (b) {
      b.classList.toggle("active", b.getAttribute("data-pose") === key);
    });
    renderPose(key);
  }

  function downloadReport(key) {
    var p = poseData(key);
    if (!p) return;
    var idx = currentCmpIndices(p);
    var cmp = compare(p, idx.bi, idx.ci);
    var payload = {
      generated_by: "saksin-motion-diff v0.7", generated_at: new Date().toISOString(),
      pose: cmp.pose, name_ko: cmp.name_ko, name_en: cmp.name_en,
      baseline: cmp.baseline, current: cmp.current, day_span: cmp.day_span,
      top_changed_joints: topChangedJoints(cmp.angles, 3),
      angles: cmp.angles, symmetry: cmp.symmetry, sway: cmp.sway,
      note: "Deltas against your own earlier session only. No scores, grades or targets. Synthetic sample data.",
      frames_per_session: DATA.frames_per_session, fps: DATA.fps, coordinate_space: DATA.coordinate_space
    };
    var blob = new Blob([JSON.stringify(payload, null, 2) + "\n"], {type: "application/json;charset=utf-8"});
    var url = URL.createObjectURL(blob);
    var a = document.createElement("a");
    a.href = url;
    a.download = "saksin_report_" + cmp.pose + "_day" + cmp.baseline.day + "-day" + cmp.current.day + ".json";
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    setTimeout(function () { URL.revokeObjectURL(url); }, 1000);
  }

  // ---------- 이벤트 ----------
  $("poseTabs").addEventListener("click", function (ev) {
    var btn = ev.target.closest ? ev.target.closest("button.pose-tab") : null;
    if (!btn) return;
    showPose(btn.getAttribute("data-pose"));
  });

  Array.prototype.forEach.call(document.querySelectorAll(".pose-panel"), function (panel) {
    var key = panel.getAttribute("data-pose");
    panel.addEventListener("click", function (ev) {
      var chip = ev.target.closest ? ev.target.closest("button.cmp-chip") : null;
      if (chip) {
        state.cmp[key] = {bi: parseInt(chip.getAttribute("data-bi"), 10), ci: parseInt(chip.getAttribute("data-ci"), 10)};
        renderPose(key);
        return;
      }
      var sortBtn = ev.target.closest ? ev.target.closest("button.sort-btn") : null;
      if (sortBtn) {
        state.sort[key] = sortBtn.getAttribute("data-sort") || "default";
        renderPose(key);
        return;
      }
      var dl = ev.target.closest ? ev.target.closest("button.report-dl") : null;
      if (dl) { downloadReport(key); return; }
      var dlCsv = ev.target.closest ? ev.target.closest("button.report-csv") : null;
      if (dlCsv) downloadCsvReport(key);
    });
    panel.addEventListener("change", function (ev) {
      var tgt = ev.target;
      if (tgt && tgt.getAttribute && tgt.getAttribute("data-role") === "deltaThreshold") {
        var v = parseFloat(tgt.value);
        state.threshold[key] = isFinite(v) && v > 0 ? v : 0;
        renderPose(key);
      }
    });
  });

  // ---------- v0.6 비교 구간 자동 재생 / 일시정지 · v0.7 속도/이동/키보드 ----------
  var playTimer = null;
  function allPairs(p) {
    var pairsList = [], n = p.days.length;
    for (var bi = 0; bi < n; bi++) for (var ci = 0; ci < n; ci++) if (bi !== ci) pairsList.push({bi: bi, ci: ci});
    return pairsList;
  }
  function pairPosition(list, idx) {
    for (var i = 0; i < list.length; i++) {
      if (list[i].bi === idx.bi && list[i].ci === idx.ci) return i;
    }
    return 0;
  }
  function stepPair(key, delta) {
    var p = poseData(key);
    if (!p) return;
    var list = allPairs(p), idx = currentCmpIndices(p);
    var pos = pairPosition(list, idx);
    state.cmp[key] = list[(pos + delta + list.length) % list.length];
    renderPose(key);
  }
  function jumpPair(key, where) {
    var p = poseData(key);
    if (!p) return;
    var list = allPairs(p);
    if (!list.length) return;
    state.cmp[key] = where === "last" ? list[list.length - 1] : list[0];
    renderPose(key);
  }
  function advancePair(key) { stepPair(key, 1); }
  function playIntervalMs() {
    var sel = $("playSpeed");
    var v = sel ? parseInt(sel.value, 10) : 1500;
    return (isFinite(v) && v >= 300) ? v : 1500;
  }
  function playStatusText() {
    var sec = playIntervalMs() / 1000;
    return "재생 중 — 현재 포즈의 비교 구간을 " + sec + "초마다 자동으로 바꿉니다. ←/→ 키로도 이동할 수 있습니다.";
  }
  function restartPlayTimer() {
    if (playTimer) { clearInterval(playTimer); playTimer = null; }
    if (state.playing) playTimer = setInterval(function () { advancePair(state.pose); }, playIntervalMs());
  }
  function stopPlay() {
    if (playTimer) { clearInterval(playTimer); playTimer = null; }
    state.playing = false;
    var btn = $("playBtn"), st = $("playStatus");
    if (btn) {
      btn.textContent = "▶ 비교 구간 자동 재생";
      btn.setAttribute("aria-pressed", "false");
    }
    if (st) st.textContent = "일시정지 — 비교 구간을 직접 고르거나 ←/→ 키로 이동할 수 있습니다.";
  }
  function togglePlay() {
    var btn = $("playBtn"), st = $("playStatus");
    if (state.playing) { stopPlay(); return; }
    state.playing = true;
    if (btn) {
      btn.textContent = "⏸ 일시정지";
      btn.setAttribute("aria-pressed", "true");
    }
    if (st) st.textContent = playStatusText();
    restartPlayTimer();
  }
  var playBtn = $("playBtn");
  if (playBtn) playBtn.addEventListener("click", togglePlay);
  var playSpeedSel = $("playSpeed");
  if (playSpeedSel) playSpeedSel.addEventListener("change", function () {
    restartPlayTimer();
    var st = $("playStatus");
    if (state.playing && st) st.textContent = playStatusText();
  });
  var playFirstBtn = $("playFirstBtn");
  if (playFirstBtn) playFirstBtn.addEventListener("click", function () { jumpPair(state.pose, "first"); });
  var playLastBtn = $("playLastBtn");
  if (playLastBtn) playLastBtn.addEventListener("click", function () { jumpPair(state.pose, "last"); });
  var playPrevBtn = $("playPrevBtn");
  if (playPrevBtn) playPrevBtn.addEventListener("click", function () { stepPair(state.pose, -1); });
  var playNextBtn = $("playNextBtn");
  if (playNextBtn) playNextBtn.addEventListener("click", function () { stepPair(state.pose, 1); });
  // v0.7 ←/→ 키보드로 비교 구간 이동 (입력·선택 요소에 포커스가 있을 때는 건너뜀)
  document.addEventListener("keydown", function (ev) {
    if (ev.altKey || ev.ctrlKey || ev.metaKey) return;
    var t = ev.target;
    var tag = (t && t.tagName ? t.tagName : "").toLowerCase();
    if (tag === "input" || tag === "select" || tag === "textarea" || (t && t.isContentEditable)) return;
    if (ev.key === "ArrowLeft") { ev.preventDefault(); stepPair(state.pose, -1); }
    else if (ev.key === "ArrowRight") { ev.preventDefault(); stepPair(state.pose, 1); }
  });

  if (state.pose) showPose(state.pose);

  // ---------- v0.5 기준(baseline) 안내 토글 ----------
  var bnToggle = $("baselineToggle");
  if (bnToggle) {
    bnToggle.addEventListener("click", function () {
      var body = $("baselineBody");
      var expanded = bnToggle.getAttribute("aria-expanded") === "true";
      bnToggle.setAttribute("aria-expanded", expanded ? "false" : "true");
      if (body) body.hidden = expanded;
      var note = $("baselineNote");
      if (note) note.classList.toggle("collapsed", expanded);
    });
  }
})();
"""



def _pose_payload(reports: list[dict]) -> dict:
    """Embed per-session summary stats so the browser can recompute any pair comparison."""
    poses = []
    for r in reports:
        spec = POSE_SPECS.get(r["pose"], {})
        angle_names = list(r["angle_drifts"].keys())
        pair_names = list(r["symmetry_series"].keys())
        days = []
        for i, s in enumerate(r["sessions"]):
            day = s.get("day")
            date_s = s.get("date", "")
            angles = {}
            for name in angle_names:
                drift = r["angle_drifts"][name][i]
                angles[name] = {"mean": drift["mean_deg"], "rom": drift["rom_deg"]}
            sym = {}
            for pair in pair_names:
                sym[pair] = r["symmetry_series"][pair][i]["ratio"]
            sway_val = r["sway_series"][i]["sway_rms"] if i < len(r["sway_series"]) else 0.0
            days.append({
                "day": day, "date": date_s, "session_id": s.get("session_id", ""),
                "angles": angles, "sway": sway_val, "symmetry": sym,
            })
        poses.append({
            "pose": r["pose"], "name_ko": r["name_ko"], "name_en": r["name_en"],
            "primary_angle": r["primary_angle"], "sway_landmark": spec.get("sway_landmark", ""),
            "angles": angle_names, "pairs": pair_names, "days": days,
        })
    return {"poses": poses}


def render_html(meta: dict, reports: list[dict]) -> str:
    # 전체 요약
    sway_changes = [r["cmp_latest"]["sway"]["change_pct"] for r in reports if r["cmp_latest"]["sway"]]
    sym_deltas = []
    for r in reports:
        for s in r["cmp_latest"]["symmetry"].values():
            sym_deltas.append(s["delta"])
    primary_deltas = [r["cmp_latest"]["angles"][r["primary_angle"]]["delta_mean"] for r in reports]
    avg_sway = sum(sway_changes) / len(sway_changes) if sway_changes else 0.0
    avg_sym = sum(sym_deltas) / len(sym_deltas) if sym_deltas else 0.0
    avg_primary = sum(primary_deltas) / len(primary_deltas) if primary_deltas else 0.0
    first_date = min(r["baseline"].get("date", "") for r in reports)
    last_date = max(r["latest"].get("date", "") for r in reports)
    n_sessions = sum(len(r["sessions"]) for r in reports)

    cards = f"""
    <section class="cards">
      <div class="card"><p class="label">관찰 세션</p><p class="value">{n_sessions}개</p><p class="sub">{len(reports)}개 포즈 × Day 1·7·30</p></div>
      <div class="card"><p class="label">기준 관찰</p><p class="value">Day 1</p><p class="sub">{esc(first_date)}</p></div>
      <div class="card"><p class="label">최근 관찰</p><p class="value">Day 30</p><p class="sub">{esc(last_date)}</p></div>
      <div class="card"><p class="label">평균 흔들림 변화</p><p class="value">{avg_sway:+.1f}%</p><p class="sub">Day 1 → Day 30 (sway RMS)</p></div>
      <div class="card"><p class="label">평균 좌우 대칭 변화</p><p class="value">{avg_sym:+.3f}</p><p class="sub">1.000 = 완전 대칭</p></div>
      <div class="card"><p class="label">주요 관절 각도 변화</p><p class="value">{avg_primary:+.1f}°</p><p class="sub">포즈별 대표 관절 평균</p></div>
    </section>"""

    tabs = []
    for i, r in enumerate(reports):
        tabs.append(
            f'<button type="button" class="pose-tab{" active" if i == 0 else ""}" data-pose="{esc(r["pose"])}">'
            f'{esc(r["name_ko"])}<span class="en">{esc(r["name_en"])}</span></button>'
        )

    pose_sections = []
    for r in reports:
        c = r["cmp_latest"]
        angle_items = [(name, a["delta_mean"]) for name, a in c["angles"].items()]
        delta_svg = svg_delta_bars(angle_items)
        sym_svg = svg_symmetry_bars(c["symmetry"])
        sway_svg = svg_tri_bars([], r["sway_series"], "sway_rms", fmt="{:.4f}")
        sway_note = "흔들림(sway RMS) · " + (c["sway"].get("landmark", "") if c["sway"] else "—")
        if c["sway"]:
            sw = c["sway"]
            sway_note += (f" · Day {r['baseline'].get('day')} {sw['baseline']:.4f} → "
                          f"Day {r['latest'].get('day')} {sw['current']:.4f} ({sw['change_pct']:+.1f}%)")

        top_joints = top_changed_joints(c["angles"], 3)
        top_rank = {t["name"]: t["rank"] for t in top_joints}
        top_inner = ("<span class='tj-label'>변화 큰 관절 Top 3</span> " + " ".join(
            f"<span class='tj-badge' data-rank='{t['rank']}'><span class='tj-rank'>TOP{t['rank']}</span>"
            f"{esc(t['name'])} <strong>{t['delta']:+.1f}°</strong></span>"
            for t in top_joints
        )) if top_joints else ""

        rom_rows = []
        for name, a in c["angles"].items():
            drifts = r["angle_drifts"][name]
            cells = "".join(
                f"<td class='amount'>{d['mean_deg']:.1f}°<br><span style='color:#667085;font-size:11px'>ROM {d['rom_deg']:.1f}°</span></td>"
                for d in drifts
            )
            delta_cls = "pos" if a["delta_mean"] >= 0 else "neg"
            rom_cls = "pos" if a["delta_rom"] <= 0 else "neg"
            mark = (f" <span class='tj-mark' title='변화 큰 관절 Top {top_rank[name]}'>TOP{top_rank[name]}</span>"
                    if name in top_rank else "")
            rom_rows.append(
                f"<tr><td class='nowrap'><strong>{esc(name)}</strong>{mark}</td>{cells}"
                f"<td class='amount {delta_cls}'>{a['delta_mean']:+.1f}°</td>"
                f"<td class='amount {rom_cls}'>{a['delta_rom']:+.1f}°</td></tr>"
            )
        day_headers = "".join(
            f"<th class='amount'>Day {esc(d['day'])} · {esc(d.get('date', ''))}</th>"
            for d in r["angle_drifts"][r["primary_angle"]]
        )
        rom_table = (
            "<div class='table-wrap'><table><thead><tr><th>관절</th>" + day_headers +
            "<th class='amount'>각도 변화<br>(Day 1→최근)</th><th class='amount'>ROM 변화<br>(Day 1→최근)</th>"
            "</tr></thead><tbody>" + "".join(rom_rows) + "</tbody></table></div>"
        )

        chips = []
        ss = r["sessions"]
        for bi in range(len(ss)):
            for ci in range(len(ss)):
                if bi == ci:
                    continue
                active = " active" if (bi == 0 and ci == len(ss) - 1) else ""
                chips.append(
                    f'<button type="button" class="cmp-chip{active}" data-bi="{bi}" data-ci="{ci}">'
                    f'Day {esc(ss[bi].get("day"))} → Day {esc(ss[ci].get("day"))}</button>'
                )

        pose_sections.append(f"""
    <section class="panel pose-panel" data-pose="{esc(r['pose'])}">
      <div class="panel-head">
        <div>
          <h2>{esc(r['name_ko'])} <span style="font-size:12px;color:#667085;font-weight:500">{esc(r['name_en'])}</span></h2>
          <p class="sub" data-role="subtitle">Day {c['baseline']['day']} ({esc(c['baseline']['date'])}) → Day {c['current']['day']} ({esc(c['current']['date'])}) · 변화량(Δ)만 표시</p>
          <div class="top-joints" data-role="topJoints" aria-live="polite">{top_inner}</div>
        </div>
        <div class="dl-group">
          <button type="button" class="btn report-dl">JSON 리포트 내려받기</button>
          <button type="button" class="btn ghost report-csv" title="현재 비교 구간의 각도·대칭·흔들림 델타를 CSV(UTF-8 BOM)로 내려받습니다">CSV 내려받기</button>
        </div>
      </div>
      <div class="cmp-row"><span class="tb-label">비교 구간</span><span data-role="chips" class="cmp-chips">{''.join(chips)}</span></div>
      <div class="delta-legend" aria-label="변화량 범례">
        <span class="dl-chip pos"><i></i>▲ + 각도 증가</span>
        <span class="dl-chip neg"><i></i>▼ − 각도 감소</span>
        <span class="dl-chip base"><i></i>기준 세션</span>
        <span class="dl-chip cur"><i></i>비교 세션</span>
        <span class="dl-chip">증가/감소는 좋고 나쁨이 아니라 방향입니다</span>
      </div>
      <div class="grid2">
        <div>
          <div class="chart-title">관절 각도 변화 (Δ°, 기준 대비)</div>
          <p class="chart-sub">0 기준 오른쪽 = 각도 증가, 왼쪽 = 감소. 좋고 나쁨이 아니라 어제의 나와의 차이입니다.</p>
          <div class="sort-row" data-role="deltaSort" role="group" aria-label="관절별 변화량 정렬">
            <span class="tb-label">정렬</span>
            <button type="button" class="sort-btn active" data-sort="default" aria-pressed="true">기본순</button>
            <button type="button" class="sort-btn" data-sort="abs" aria-pressed="false">큰 변화순 ↓</button>
            <label class="threshold-note">변화 임계값
              <select class="threshold-select" data-role="deltaThreshold" aria-label="변화 임계값(도)">
                <option value="0">전체</option>
                <option value="1">|Δ| ≥ 1°</option>
                <option value="3">|Δ| ≥ 3°</option>
                <option value="5">|Δ| ≥ 5°</option>
              </select>
            </label>
          </div>
          <p class="chart-sub" data-role="thresholdNote">변화 임계값: 전체 표시 — 임계값을 올리면 작은 노이즈를 숨길 수 있습니다. 정렬: 기본순</p>
          <div data-role="delta">{delta_svg}</div>
        </div>
        <div>
          <div class="chart-title">흔들림 (sway RMS, 낮을수록 고요함)</div>
          <p class="chart-sub" data-role="sway-note">{esc(sway_note)}</p>
          <div data-role="sway">{sway_svg}</div>
        </div>
      </div>
      <div class="grid2" style="margin-top:8px">
        <div>
          <div class="chart-title">좌우 대칭 비율 (1.000 = 완전 대칭)</div>
          <p class="chart-sub">min(좌, 우) / max(좌, 우) — 평균 관절 각도 기준</p>
          <div data-role="sym">{sym_svg}</div>
        </div>
        <div>
          <div class="chart-title">세션별 각도 · 가동범위(ROM)</div>
          <p class="chart-sub">평균 각도(°), 아래 작은 글씨는 프레임 내 ROM(°)</p>
          <div data-role="romtable">{rom_table}</div>
        </div>
      </div>
    </section>""")

    payload_obj = _pose_payload(reports)
    payload_obj.update({
        "fps": meta.get("fps"), "frames_per_session": meta.get("frames_per_session"),
        "coordinate_space": meta.get("coordinate_space"),
    })
    payload = json.dumps(payload_obj, ensure_ascii=False).replace("</", "<\\/")

    return f"""<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>sākṣin · motion diff — Day 1 → Day 30 관찰 리포트</title>
<style>{CSS}</style>
</head>
<body>
<header class="top">
  <div class="wrap">
    <p class="eyebrow">sākṣin · motion diff — witness your own change · v0.7</p>
    <h1>오늘의 나를 어제의 나와 비교하기 <span class="tag">합성 샘플</span></h1>
    <p class="lead">점수·등급·이상적인 각도는 없습니다. Day 1 · Day 7 · Day 30 세션을 나란히 놓고 흔들림, 좌우 대칭, 가동범위(ROM)의 변화만 기록합니다. 영상은 저장되지 않습니다.</p>
  </div>
</header>
<main class="wrap">
  <blockquote class="philosophy"><strong>sākṣin (साक्षिन्) — “목격자”.</strong> 판단하지 않고 지켜봅니다. 오늘의 몸을 어제의 몸과 견주어 보되, 누구의 ‘정답 자세’와도 견주지 않습니다.</blockquote>
  <section class="baseline-note" id="baselineNote" aria-label="기준 안내">
    <button type="button" class="bn-toggle" id="baselineToggle" aria-expanded="true" aria-controls="baselineBody"><span>절대 점수는 없습니다 — 왜 어제의 나와 오늘의 나만 비교할까요?</span><span class="bn-chev" aria-hidden="true">▾</span></button>
    <div class="bn-body" id="baselineBody">
      <p><strong>어제의 나와 오늘의 나만 비교합니다.</strong> 이 리포트에는 절대 점수·등급·합격선이 없습니다 — 누구의 ‘정답 자세’와도 견주지 않고, 내가 가장 먼저 기록한 세션(기준, baseline)과의 변화량(Δ)만 보여 줍니다.</p>
      <ul>
        <li>몸은 사람마다 다르고 어제와 오늘도 다릅니다. 하나의 이상형 각도에 맞추면 낙인만 남습니다.</li>
        <li>비교 구간을 바꾸면 그 첫 세션이 기준이 됩니다. 모든 숫자는 “기준 대비 +/−”입니다.</li>
        <li>증가·감소는 좋고 나쁨이 아니라 방향이며, 스스로 기록한 변화를 지켜보기 위한 것입니다.</li>
      </ul>
    </div>
  </section>
  <section class="panel">
    <div class="panel-head"><div><h2 style="margin:0">포즈 선택 · 비교 구간</h2><p class="sub" style="margin:4px 0 0">포즈를 고르고, 어느 두 세션을 견줄지 선택하세요. 모든 차트가 즉시 다시 그려집니다.</p></div></div>
    <div id="poseTabs" class="pose-tabs">{''.join(tabs)}</div>
    <div class="play-row">
      <button type="button" class="btn" id="playBtn" aria-pressed="false">▶ 비교 구간 자동 재생</button>
      <label class="play-speed">재생 속도
        <select id="playSpeed" class="threshold-select" aria-label="자동 재생 속도">
          <option value="1000">빠르게 (1초)</option>
          <option value="1500" selected>보통 (1.5초)</option>
          <option value="2500">느리게 (2.5초)</option>
          <option value="4000">아주 느리게 (4초)</option>
        </select>
      </label>
      <button type="button" class="btn ghost" id="playFirstBtn" aria-keyshortcuts="Home" title="첫 번째 비교 구간으로 이동">⏮ 처음</button>
      <button type="button" class="btn ghost" id="playPrevBtn" aria-keyshortcuts="ArrowLeft" title="이전 비교 구간 (←)">← 이전</button>
      <button type="button" class="btn ghost" id="playNextBtn" aria-keyshortcuts="ArrowRight" title="다음 비교 구간 (→)">다음 →</button>
      <button type="button" class="btn ghost" id="playLastBtn" aria-keyshortcuts="End" title="마지막 비교 구간으로 이동">끝 ⏭</button>
      <span class="play-status" id="playStatus" role="status" aria-live="polite">재생을 누르면 현재 포즈의 비교 구간(Day→Day)을 자동으로 순회합니다. ←/→ 키로도 이전·다음 비교 구간으로 이동할 수 있습니다.</span>
    </div>
  </section>
{cards}
{''.join(pose_sections)}
  <section class="panel">
    <h2>이 리포트를 읽는 방법</h2>
    <ul style="margin:0;padding-left:18px;font-size:13px;color:#344054">
      <li><strong>각도 변화(Δ°)</strong> — 각 세션의 프레임별 관절 각도(관절 3점 사이 내각)를 앞뒤 10%를 잘라낸 뒤 평균낸 값의 차이.</li>
      <li><strong>흔들림(sway RMS)</strong> — 연속 프레임 간 해당 랜드마크 위치 변화의 제곱평균 제곱근(정규화 좌표 단위). 낮을수록 프레임 간 움직임이 적음.</li>
      <li><strong>좌우 대칭 비율</strong> — 같은 종류의 좌·우 관절 각도의 평균값으로 <code>min(좌, 우) / max(좌, 우)</code>. 1.000에 가까울수록 좌우가 비슷함.</li>
      <li><strong>ROM (Range of Motion)</strong> — 한 세션 안에서 관절 각도의 최댓값 − 최솟값. 세션 간 차이는 <em>ROM 변화</em>로 표시.</li>
      <li><strong>기준(baseline)</strong> — 비교 구간의 첫 세션. 모든 변화량은 이 세션과의 차이입니다.</li>
      <li><strong>JSON 리포트</strong> — 선택한 포즈·비교 구간의 델타를 JSON 파일로 내려받아 직접 보관하거나 다른 도구에 연결할 수 있습니다.</li>
      <li><strong>CSV 내려받기</strong> — 같은 비교 구간의 각도(평균·ROM 변화)·좌우 대칭·흔들림 델타를 한 줄씩 담은 CSV(UTF-8 BOM)로 Excel·스프레드시트에서 바로 열 수 있습니다.</li>
      <li><strong>변화 큰 관절 Top 3</strong> — 현재 비교 구간에서 |Δ 각도|가 큰 관절 3개를 포즈 패널 위 배지와 ROM 표의 TOP 표시로 강조합니다 (좋고 나쁨이 아니라 크기 기준).</li>
    </ul>
    <p class="note">경고: 통증이 있거나 어지럽다면 연습을 멈추고 전문가와 상담하세요. 이 리포트는 진단이 아니며, 데이터는 합성(synthetic) 샘플입니다. <strong>큰 변화순</strong> 정렬과 <strong>변화 임계값</strong>으로 작은 변화를 숨기거나, <strong>비교 구간 자동 재생</strong>(속도 선택 · 처음/끝 이동 · ←/→ 키보드)으로 여러 비교 쌍을 차례로 볼 수 있습니다.</p>
  </section>
  {related_demos_nav("saksin-motion-diff")}
  <footer>
    <p>이 리포트는 <code>scripts/demo_diff.py</code> 가 <code>data/sample_sessions.json</code> 으로부터 자동 생성했습니다(표준 라이브러리만 사용, 외부 요청 없음). 합성 샘플 데이터이며 실존 인물의 영상·세션 정보가 아닙니다.</p>
  </footer>
</main>
<script id="saksinData" type="application/json">{payload}</script>
<script>{SK_JS}</script>
</body>
</html>
"""


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="sākṣin motion diff: 여러 날짜의 세션을 기준 세션과 비교해 HTML 리포트를 만듭니다.",
    )
    parser.add_argument("--input", "-i", default=str(DEFAULT_INPUT),
                        help="세션 JSON 경로 (기본: data/sample_sessions.json)")
    parser.add_argument("--output", "-o", default=str(DEFAULT_OUTPUT),
                        help="HTML 리포트 경로 (기본: docs/index.html)")
    parser.add_argument("--no-html", action="store_true", help="HTML 리포트 생성 생략")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        meta, sessions = load_sessions(Path(args.input))
        reports = build_pose_reports(sessions)
        if not reports:
            raise DemoError("비교할 포즈 세션이 부족합니다(포즈당 최소 2개 세션 필요).")
    except DemoError as exc:
        print(f"오류: {exc}", file=sys.stderr)
        return 2

    print_report(reports, Path(args.input))

    if not args.no_html:
        out_path = Path(args.output)
        try:
            doc = render_html(meta, reports)
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_text(doc, encoding="utf-8")
        except OSError as exc:
            print(f"오류: HTML 리포트를 쓸 수 없습니다: {out_path} ({exc})", file=sys.stderr)
            return 2
        print(f"\nHTML 리포트 생성: {out_path}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
