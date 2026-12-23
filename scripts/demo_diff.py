#!/usr/bin/env python3
"""saksin-motion-diff — CLI demo & standalone HTML summary generator.

Reads `data/sample_sessions.json` (synthetic Day 1 / Day 7 / Day 30 sessions for
Tadasana, Vrksasana and Virabhadrasana II), compares the latest session against
the baseline for each pose, prints a delta-only summary and writes
`docs/index.html` (inline CSS + SVG, zero external requests, zero scores).

Usage:
    python3 scripts/demo_diff.py
    python3 scripts/demo_diff.py --input data/sample_sessions.json --output docs/index.html
"""
from __future__ import annotations

import argparse
import html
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
"""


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

    pose_sections = []
    for r in reports:
        c = r["cmp_latest"]
        angle_items = [(name, a["delta_mean"]) for name, a in c["angles"].items()]
        delta_svg = svg_delta_bars(angle_items)
        sym_svg = svg_symmetry_bars(c["symmetry"])
        sway_svg = svg_tri_bars([], r["sway_series"], "sway_rms", fmt="{:.4f}")

        # ROM by session per angle (Day 1 / Day 7 / Day 30)
        rom_rows = []
        for name, a in c["angles"].items():
            drifts = r["angle_drifts"][name]
            cells = "".join(
                f"<td class='amount'>{d['mean_deg']:.1f}°<br><span style='color:#667085;font-size:11px'>ROM {d['rom_deg']:.1f}°</span></td>"
                for d in drifts
            )
            delta_cls = "pos" if a["delta_mean"] >= 0 else "neg"
            rom_cls = "pos" if a["delta_rom"] <= 0 else "neg"
            rom_rows.append(
                f"<tr><td class='nowrap'><strong>{esc(name)}</strong></td>{cells}"
                f"<td class='amount {delta_cls}'>{a['delta_mean']:+.1f}°</td>"
                f"<td class='amount {rom_cls}'>{a['delta_rom']:+.1f}°</td></tr>"
            )
        day_headers = "".join(
            f"<th class='amount'>Day {esc(d['day'])} · {esc(d.get('date',''))}</th>"
            for d in r["angle_drifts"][r["primary_angle"]]
        )
        rom_table = (
            "<div class='table-wrap'><table><thead><tr><th>관절</th>" + day_headers +
            "<th class='amount'>각도 변화<br>(Day 1→최근)</th><th class='amount'>ROM 변화<br>(Day 1→최근)</th>"
            "</tr></thead><tbody>" + "".join(rom_rows) + "</tbody></table></div>"
        )

        pose_sections.append(f"""
    <section class="panel">
      <h2>{esc(r['name_ko'])} <span style="font-size:12px;color:#667085;font-weight:500">{esc(r['name_en'])}</span></h2>
      <p class="sub">Day {c['baseline']['day']} ({esc(c['baseline']['date'])}) → Day {c['current']['day']} ({esc(c['current']['date'])}) · 변화량(Δ)만 표시</p>
      <div class="grid2">
        <div>
          <div class="chart-title">관절 각도 변화 (Δ°, Day 1 → 최근)</div>
          <p class="chart-sub">0 기준 오른쪽 = 각도 증가, 왼쪽 = 감소. 좋고 나쁨이 아니라 어제의 나와의 차이입니다.</p>
          {delta_svg}
        </div>
        <div>
          <div class="chart-title">흔들림 (sway RMS, 낮을수록 고요함)</div>
          <p class="chart-sub">연속 프레임 간 위치 변화의 제곱평균 제곱근 · {esc(c['sway'].get('landmark',''))}</p>
          {sway_svg}
        </div>
      </div>
      <div class="grid2" style="margin-top:8px">
        <div>
          <div class="chart-title">좌우 대칭 비율 (1.000 = 완전 대칭)</div>
          <p class="chart-sub">min(좌, 우) / max(좌, 우) — 평균 관절 각도 기준</p>
          {sym_svg}
        </div>
        <div>
          <div class="chart-title">세션별 각도 · 가동범위(ROM)</div>
          <p class="chart-sub">평균 각도(°), 아래 작은 글씨는 프레임 내 ROM(°)</p>
          {rom_table}
        </div>
      </div>
    </section>""")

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
    <p class="eyebrow">sākṣin · motion diff — witness your own change</p>
    <h1>오늘의 나를 어제의 나와 비교하기 <span class="tag">합성 샘플</span></h1>
    <p class="lead">점수·등급·이상적인 각도는 없습니다. Day 1 · Day 7 · Day 30 세션을 나란히 놓고 흔들림, 좌우 대칭, 가동범위(ROM)의 변화만 기록합니다. 영상은 저장되지 않습니다.</p>
  </div>
</header>
<main class="wrap">
  <blockquote class="philosophy"><strong>sākṣin (साक्षिन्) — “목격자”.</strong> 판단하지 않고 지켜봅니다. 오늘의 몸을 어제의 몸과 견주어 보되, 누구의 ‘정답 자세’와도 견주지 않습니다.</blockquote>
{cards}
{''.join(pose_sections)}
  <section class="panel">
    <h2>이 리포트를 읽는 방법</h2>
    <ul style="margin:0;padding-left:18px;font-size:13px;color:#344054">
      <li><strong>각도 변화(Δ°)</strong> — 각 세션의 프레임별 관절 각도(관절 3점 사이 내각)를 앞뒤 10%를 잘라낸 뒤 평균낸 값의 차이.</li>
      <li><strong>흔들림(sway RMS)</strong> — 연속 프레임 간 해당 랜드마크 위치 변화의 제곱평균 제곱근(정규화 좌표 단위). 낮을수록 프레임 간 움직임이 적음.</li>
      <li><strong>좌우 대칭 비율</strong> — 같은 종류의 좌·우 관절 각도의 평균값으로 <code>min(좌, 우) / max(좌, 우)</code>. 1.000에 가까울수록 좌우가 비슷함.</li>
      <li><strong>ROM (Range of Motion)</strong> — 한 세션 안에서 관절 각도의 최댓값 − 최솟값. 세션 간 차이는 <em>ROM 변화</em>로 표시.</li>
      <li><strong>기준(baseline)</strong> — 가장 이른 날의 세션(Day 1). 모든 변화량은 이 세션과의 차이입니다.</li>
    </ul>
    <p class="note">경고: 통증이 있거나 어지럽다면 연습을 멈추고 전문가와 상담하세요. 이 리포트는 진단이 아니며, 데이터는 합성(synthetic) 샘플입니다.</p>
  </section>
  <footer>
    <p>이 리포트는 <code>scripts/demo_diff.py</code> 가 <code>data/sample_sessions.json</code> 으로부터 자동 생성했습니다(표준 라이브러리만 사용, 외부 요청 없음). 합성 샘플 데이터이며 실존 인물의 영상·세션 정보가 아닙니다.</p>
  </footer>
</main>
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
