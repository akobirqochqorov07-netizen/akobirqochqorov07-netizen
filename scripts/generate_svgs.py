#!/usr/bin/env python3
"""Generate animated Dark Terminal SVG cards for Akobir's GitHub Profile README."""

from __future__ import annotations

import datetime as dt
import html
import os
import re
import urllib.request
from pathlib import Path

USERNAME = os.environ.get("GITHUB_USERNAME", "akobirqochqorov07-netizen")
ROOT_DIR = Path(__file__).resolve().parent.parent
ASSETS_DIR = ROOT_DIR / "assets"

# GitHub dark-mode contribution palette
LEVEL_COLORS = {
    0: "#161b22",
    1: "#0e4429",
    2: "#006d32",
    3: "#26a641",
    4: "#39d353",
}

MONTH_NAMES = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def fetch_public_contributions(username: str) -> list[tuple[dt.date, int, int]]:
    """Fetch daily contribution counts and levels from GitHub's public contributions page."""
    url = f"https://github.com/users/{username}/contributions"
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 (compatible; GitHubProfileSVG/1.0)",
            "Accept": "text/html",
        },
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        body = resp.read().decode("utf-8", errors="replace")

    # Match <td ... data-date="YYYY-MM-DD" ... data-level="0..4" ...>
    day_pattern = re.compile(
        r'data-date="(\d{4}-\d{2}-\d{2})"[^>]*data-level="(\d)"[^>]*id="([^"]+)"'
    )
    # Tooltip text maps id -> "N contributions on ..." or "No contributions on ..."
    tip_pattern = re.compile(r'for="([^"]+)"[^>]*>([^<]+)</tool-tip>')

    tips: dict[str, int] = {}
    for cell_id, text in tip_pattern.findall(body):
        m = re.match(r"(\d+)\s+contribution", text.strip())
        tips[cell_id] = int(m.group(1)) if m else 0

    days: list[tuple[dt.date, int, int]] = []
    for date_str, level_str, cell_id in day_pattern.findall(body):
        d = dt.date.fromisoformat(date_str)
        level = int(level_str)
        count = tips.get(cell_id, level * 2)
        days.append((d, count, level))

    days.sort(key=lambda x: x[0])
    return days


def fallback_contributions() -> list[tuple[dt.date, int, int]]:
    """Deterministic fallback dataset when offline so local previews still render cleanly."""
    today = dt.date.today()
    start = today - dt.timedelta(days=364)
    days: list[tuple[dt.date, int, int]] = []
    for i in range(365):
        d = start + dt.timedelta(days=i)
        # Subtle wave pattern
        val = (i * 7 + d.weekday() * 3) % 11
        if val < 4:
            count, level = 0, 0
        elif val < 6:
            count, level = 2, 1
        elif val < 8:
            count, level = 5, 2
        elif val < 10:
            count, level = 9, 3
        else:
            count, level = 14, 4
        days.append((d, count, level))
    return days


def compute_stats(days: list[tuple[dt.date, int, int]]) -> dict:
    """Compute streak, active days, best day, average, and monthly totals."""
    total = sum(c for _, c, _ in days)
    active_days = sum(1 for _, c, _ in days if c > 0)
    total_days = max(len(days), 1)
    best_date, best_count, _ = max(days, key=lambda x: x[1], default=(dt.date.today(), 0, 0))
    avg_active = round(total / active_days, 1) if active_days else 0.0

    # Longest streak
    longest = 0
    longest_start = longest_end = None
    cur = 0
    cur_start = None
    for d, c, _ in days:
        if c > 0:
            if cur == 0:
                cur_start = d
            cur += 1
            if cur >= longest:
                longest = cur
                longest_start = cur_start
                longest_end = d
        else:
            cur = 0

    # Current streak (walk backwards, allow today to be 0 if yesterday > 0)
    current = 0
    curr_end = None
    curr_start = None
    rev = list(reversed(days))
    idx = 0
    if rev and rev[0][1] == 0:
        idx = 1
    while idx < len(rev) and rev[idx][1] > 0:
        d = rev[idx][0]
        if curr_end is None:
            curr_end = d
        curr_start = d
        current += 1
        idx += 1

    # Last 12 months totals
    monthly: dict[tuple[int, int], int] = {}
    for d, c, _ in days:
        key = (d.year, d.month)
        monthly[key] = monthly.get(key, 0) + c
    sorted_months = sorted(monthly.items())[-12:]

    def fmt_range(s: dt.date | None, e: dt.date | None) -> str:
        if not s or not e:
            return "No active streak"
        return f"{MONTH_NAMES[s.month - 1]} {s.day} - {MONTH_NAMES[e.month - 1]} {e.day}"

    return {
        "total": total,
        "active_days": active_days,
        "total_days": total_days,
        "active_pct": round(active_days * 100 / total_days),
        "best_count": best_count,
        "best_date": f"{MONTH_NAMES[best_date.month - 1]} {best_date.day}",
        "avg_active": avg_active,
        "current_streak": current,
        "current_range": fmt_range(curr_start, curr_end),
        "longest_streak": longest,
        "longest_range": fmt_range(longest_start, longest_end),
        "monthly": sorted_months,
    }


def render_contributions_svg(days: list[tuple[dt.date, int, int]], stats: dict) -> str:
    """Render the top animated contribution heatmap terminal card."""
    width = 860
    height = 205
    cell = 11
    gap = 3
    step = cell + gap
    origin_x = 46
    origin_y = 66

    # Group into Sunday-start weeks
    first_date = days[0][0]
    # Python weekday: Mon=0..Sun=6 -> offset from Sunday
    pad_start = (first_date.weekday() + 1) % 7
    padded: list[tuple[dt.date, int, int] | None] = [None] * pad_start + list(days)
    weeks = [padded[i : i + 7] for i in range(0, len(padded), 7)]
    weeks = weeks[-53:]  # Fit cleanly in 53 columns

    month_labels: list[str] = []
    last_month = None
    cells_svg: list[str] = []

    for col, week in enumerate(weeks):
        x = origin_x + col * step
        delay = round(0.02 * col, 2)
        for row, item in enumerate(week):
            if item is None:
                continue
            d, count, level = item
            if row == 0 and d.month != last_month:
                last_month = d.month
                month_labels.append(
                    f'<text x="{x}" y="{origin_y - 10}" class="label">{MONTH_NAMES[d.month - 1]}</text>'
                )
            y = origin_y + row * step
            color = LEVEL_COLORS.get(level, "#161b22")
            glow = ' filter="url(#glow)"' if level >= 3 else ""
            cells_svg.append(
                f'<rect x="{x}" y="{y}" width="{cell}" height="{cell}" rx="2.5" '
                f'fill="{color}" class="cell" style="animation-delay:{delay}s"{glow}>'
                f'<title>{d.isoformat()}: {count} contributions</title></rect>'
            )

    day_labels = [
        (1, "Mon"),
        (3, "Wed"),
        (5, "Fri"),
    ]
    day_labels_svg = "\n    ".join(
        f'<text x="16" y="{origin_y + r * step + 9}" class="label">{lbl}</text>'
        for r, lbl in day_labels
    )

    total_fmt = f"{stats['total']:,}"
    prompt_user = f"{USERNAME.split('-')[0]}@github"

    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" fill="none">
  <defs>
    <filter id="glow" x="-30%" y="-30%" width="160%" height="160%">
      <feGaussianBlur stdDeviation="1.6" result="blur"/>
      <feMerge>
        <feMergeNode in="blur"/>
        <feMergeNode in="SourceGraphic"/>
      </feMerge>
    </filter>
  </defs>
  <style>
    .bg {{ fill: #0d1117; stroke: #30363d; stroke-width: 1; }}
    .mono {{ font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace; }}
    .prompt {{ font-size: 13px; font-weight: 600; fill: #e6edf3; }}
    .accent {{ fill: #39d353; }}
    .muted {{ fill: #8b949e; }}
    .label {{ font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace; font-size: 10px; fill: #8b949e; }}
    .footer {{ font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace; font-size: 11px; fill: #c9d1d9; }}
    .cell {{ opacity: 0; animation: fadeIn 0.45s ease forwards; }}
    .cursor {{ animation: blink 1.1s step-end infinite; }}
    @keyframes fadeIn {{
      from {{ opacity: 0; transform: scale(0.85); }}
      to {{ opacity: 1; transform: scale(1); }}
    }}
    @keyframes blink {{
      0%, 100% {{ opacity: 1; }}
      50% {{ opacity: 0; }}
    }}
  </style>

  <rect x="0.5" y="0.5" width="{width - 1}" height="{height - 1}" rx="12" class="bg"/>

  <!-- Terminal Header -->
  <circle cx="22" cy="22" r="5" fill="#ff5f56"/>
  <circle cx="38" cy="22" r="5" fill="#ffbd2e"/>
  <circle cx="54" cy="22" r="5" fill="#27c93f"/>
  <text x="{width // 2}" y="26" text-anchor="middle" class="mono prompt">
    <tspan class="accent">{html.escape(prompt_user)}</tspan>
    <tspan class="muted"> ~ $ </tspan>
    <tspan>./contributions.sh</tspan>
    <tspan class="accent cursor">_</tspan>
  </text>

  <!-- Month & Day Labels -->
  {"".join(month_labels)}
  {day_labels_svg}

  <!-- Heatmap Grid -->
  {"".join(cells_svg)}

  <!-- Footer -->
  <text x="18" y="{height - 16}" class="footer">
    <tspan class="accent" font-weight="700">{total_fmt}</tspan>
    <tspan> contributions in the last year</tspan>
  </text>
  <text x="{width - 18}" y="{height - 16}" text-anchor="end" class="label">Less</text>
  <rect x="{width - 110}" y="{height - 25}" width="9" height="9" rx="2" fill="#161b22"/>
  <rect x="{width - 98}" y="{height - 25}" width="9" height="9" rx="2" fill="#0e4429"/>
  <rect x="{width - 86}" y="{height - 25}" width="9" height="9" rx="2" fill="#006d32"/>
  <rect x="{width - 74}" y="{height - 25}" width="9" height="9" rx="2" fill="#26a641"/>
  <rect x="{width - 62}" y="{height - 25}" width="9" height="9" rx="2" fill="#39d353"/>
  <text x="{width - 48}" y="{height - 16}" class="label">More</text>
</svg>
'''


ASCII_LINES = [
    "     _    _  _____  ____ ___ ____  ",
    "    / \\  | |/ / _ \\| __ )_ _|  _ \\ ",
    "   / _ \\ | ' / | | |  _ \\| || |_) |",
    "  / ___ \\| . \\ |_| | |_) | ||  _ &lt; ",
    " /_/   \\_\\_|\\_\\___/|____/___|_| \\_\\",
    "                                   ",
    "  ┌─────────────────────────────┐  ",
    "  │  > role: Frontend Engineer  │  ",
    "  │  > stack: Next.js · TS      │  ",
    "  │  > focus: UI &amp; AI Apps      │  ",
    "  │  > edu: PDP University '27  │  ",
    "  │  > loc: Uzbekistan          │  ",
    "  └─────────────────────────────┘  ",
]


def render_whoami_svg(stats: dict) -> str:
    """Render the dual-terminal whoami card (ASCII + Stats & Monthly Bar Chart)."""
    width = 860
    height = 350
    left_w = 415
    right_x = 435
    right_w = 425
    prompt_user = f"{USERNAME.split('-')[0]}@github"

    # Left terminal ASCII lines with staggered typing fade-in
    ascii_svg: list[str] = []
    for idx, line in enumerate(ASCII_LINES):
        y = 104 + idx * 17
        delay = round(0.08 * idx, 2)
        color = "#39d353" if idx < 5 else "#c9d1d9"
        ascii_svg.append(
            f'<text x="24" y="{y}" class="ascii" fill="{color}" '
            f'style="animation-delay:{delay}s" xml:space="preserve">{line}</text>'
        )

    # Monthly bar chart (right terminal bottom)
    monthly = stats["monthly"]
    max_m = max((c for _, c in monthly), default=1) or 1
    chart_x = right_x + 22
    chart_base_y = 312
    chart_max_h = 56
    bar_w = 20
    bar_gap = 10

    bars_svg: list[str] = []
    for i, ((_yr, mo), cnt) in enumerate(monthly):
        bx = chart_x + i * (bar_w + bar_gap)
        bh = max(4, round((cnt / max_m) * chart_max_h)) if cnt > 0 else 3
        by = chart_base_y - bh
        is_peak = cnt == max_m and cnt > 0
        fill = "#39d353" if is_peak else "#26a641"
        delay = round(0.3 + i * 0.05, 2)
        bars_svg.append(
            f'<rect x="{bx}" y="{by}" width="{bar_w}" height="{bh}" rx="3" '
            f'fill="{fill}" class="bar" style="animation-delay:{delay}s; transform-origin:{bx}px {chart_base_y}px">'
            f'<title>{MONTH_NAMES[mo - 1]}: {cnt} contributions</title></rect>'
        )
        if is_peak:
            bars_svg.append(
                f'<text x="{bx + bar_w // 2}" y="{by - 5}" text-anchor="middle" '
                f'class="peak">{cnt:,}</text>'
            )
        bars_svg.append(
            f'<text x="{bx + bar_w // 2}" y="{chart_base_y + 13}" text-anchor="middle" '
            f'class="m-lbl">{MONTH_NAMES[mo - 1][0]}</text>'
        )

    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" fill="none">
  <style>
    .bg {{ fill: #0d1117; stroke: #30363d; stroke-width: 1; }}
    .sub {{ fill: #0a0e14; stroke: #21262d; stroke-width: 1; }}
    .mono {{ font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace; }}
    .prompt {{ font-size: 13px; font-weight: 600; fill: #e6edf3; }}
    .title {{ font-size: 11px; fill: #8b949e; }}
    .accent {{ fill: #39d353; }}
    .muted {{ fill: #8b949e; }}
    .ascii {{ font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace; font-size: 12.5px; opacity: 0; animation: lineIn 0.35s ease forwards; }}
    .k {{ font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace; font-size: 11px; fill: #8b949e; }}
    .v {{ font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace; font-size: 20px; font-weight: 700; fill: #e6edf3; }}
    .v-green {{ fill: #39d353; }}
    .s {{ font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace; font-size: 10px; fill: #6e7681; }}
    .m-lbl {{ font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace; font-size: 9.5px; fill: #8b949e; }}
    .peak {{ font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace; font-size: 10px; font-weight: 700; fill: #e6edf3; }}
    .bar {{ transform: scaleY(0); animation: growUp 0.55s cubic-bezier(0.22, 1, 0.36, 1) forwards; }}
    .cursor {{ animation: blink 1.1s step-end infinite; }}
    @keyframes lineIn {{
      from {{ opacity: 0; transform: translateY(3px); }}
      to {{ opacity: 1; transform: translateY(0); }}
    }}
    @keyframes growUp {{
      from {{ transform: scaleY(0); }}
      to {{ transform: scaleY(1); }}
    }}
    @keyframes blink {{
      0%, 100% {{ opacity: 1; }}
      50% {{ opacity: 0; }}
    }}
  </style>

  <!-- Outer Header -->
  <text x="{width // 2}" y="22" text-anchor="middle" class="mono prompt">
    <tspan class="accent">{html.escape(prompt_user)}</tspan>
    <tspan class="muted"> ~ $ </tspan>
    <tspan>whoami</tspan>
    <tspan class="accent cursor">_</tspan>
  </text>

  <!-- Left Terminal Window -->
  <rect x="0.5" y="38.5" width="{left_w}" height="{height - 39}" rx="12" class="bg"/>
  <circle cx="22" cy="58" r="5" fill="#ff5f56"/>
  <circle cx="38" cy="58" r="5" fill="#ffbd2e"/>
  <circle cx="54" cy="58" r="5" fill="#27c93f"/>
  <text x="{left_w // 2}" y="62" text-anchor="middle" class="mono title">akobir ~ ascii</text>
  <line x1="1" y1="76" x2="{left_w}" y2="76" stroke="#21262d"/>

  {"".join(ascii_svg)}

  <text x="20" y="{height - 16}" class="s">
    <tspan class="accent">&gt;</tspan> building fast web &amp; AI products
  </text>

  <!-- Right Terminal Window -->
  <rect x="{right_x}.5" y="38.5" width="{right_w - 1}" height="{height - 39}" rx="12" class="bg"/>
  <circle cx="{right_x + 22}" cy="58" r="5" fill="#ff5f56"/>
  <circle cx="{right_x + 38}" cy="58" r="5" fill="#ffbd2e"/>
  <circle cx="{right_x + 54}" cy="58" r="5" fill="#27c93f"/>
  <text x="{right_x + right_w // 2}" y="62" text-anchor="middle" class="mono title">akobir ~ stats</text>
  <line x1="{right_x + 1}" y1="76" x2="{width - 1}" y2="76" stroke="#21262d"/>

  <!-- 2x3 Stats Grid -->
  <rect x="{right_x + 14}" y="88" width="192" height="48" rx="8" class="sub"/>
  <text x="{right_x + 24}" y="104" class="k"><tspan class="accent">$</tspan> current streak</text>
  <text x="{right_x + 24}" y="126" class="v v-green">{stats['current_streak']} <tspan class="s">days</tspan></text>

  <rect x="{right_x + 216}" y="88" width="192" height="48" rx="8" class="sub"/>
  <text x="{right_x + 226}" y="104" class="k"><tspan class="accent">$</tspan> longest streak</text>
  <text x="{right_x + 226}" y="126" class="v">{stats['longest_streak']} <tspan class="s">days</tspan></text>

  <rect x="{right_x + 14}" y="142" width="192" height="48" rx="8" class="sub"/>
  <text x="{right_x + 24}" y="158" class="k"><tspan class="accent">$</tspan> contributions</text>
  <text x="{right_x + 24}" y="180" class="v">{stats['total']:,}</text>

  <rect x="{right_x + 216}" y="142" width="192" height="48" rx="8" class="sub"/>
  <text x="{right_x + 226}" y="158" class="k"><tspan class="accent">$</tspan> active days</text>
  <text x="{right_x + 226}" y="180" class="v">{stats['active_days']} <tspan class="s">/ {stats['total_days']} ({stats['active_pct']}%)</tspan></text>

  <rect x="{right_x + 14}" y="196" width="192" height="48" rx="8" class="sub"/>
  <text x="{right_x + 24}" y="212" class="k"><tspan class="accent">$</tspan> best day</text>
  <text x="{right_x + 24}" y="234" class="v">{stats['best_count']} <tspan class="s">({stats['best_date']})</tspan></text>

  <rect x="{right_x + 216}" y="196" width="192" height="48" rx="8" class="sub"/>
  <text x="{right_x + 226}" y="212" class="k"><tspan class="accent">$</tspan> avg / active day</text>
  <text x="{right_x + 226}" y="234" class="v">{stats['avg_active']}</text>

  <!-- Monthly Bar Chart -->
  <text x="{right_x + 22}" y="262" class="k"><tspan class="accent">$</tspan> contributions / month</text>
  {"".join(bars_svg)}
</svg>
'''


def render_links_svg() -> str:
    """Render the bottom ./links.sh terminal card with stack and featured repos."""
    width = 860
    height = 138
    prompt_user = f"{USERNAME.split('-')[0]}@github"

    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" fill="none">
  <style>
    .bg {{ fill: #0d1117; stroke: #30363d; stroke-width: 1; }}
    .pill {{ fill: #161b22; stroke: #30363d; stroke-width: 1; }}
    .mono {{ font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace; }}
    .prompt {{ font-size: 13px; font-weight: 600; fill: #e6edf3; }}
    .accent {{ fill: #39d353; }}
    .muted {{ fill: #8b949e; }}
    .txt {{ font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace; font-size: 11.5px; fill: #c9d1d9; }}
    .cursor {{ animation: blink 1.1s step-end infinite; }}
    @keyframes blink {{
      0%, 100% {{ opacity: 1; }}
      50% {{ opacity: 0; }}
    }}
  </style>

  <rect x="0.5" y="0.5" width="{width - 1}" height="{height - 1}" rx="12" class="bg"/>
  <circle cx="22" cy="22" r="5" fill="#ff5f56"/>
  <circle cx="38" cy="22" r="5" fill="#ffbd2e"/>
  <circle cx="54" cy="22" r="5" fill="#27c93f"/>
  <text x="{width // 2}" y="26" text-anchor="middle" class="mono prompt">
    <tspan class="accent">{html.escape(prompt_user)}</tspan>
    <tspan class="muted"> ~ $ </tspan>
    <tspan>./links.sh</tspan>
    <tspan class="accent cursor">_</tspan>
  </text>

  <text x="22" y="58" class="txt">
    <tspan class="accent">stack</tspan>
    <tspan class="muted">    → </tspan>
    <tspan>Next.js · React · TypeScript · Tailwind CSS · Python</tspan>
  </text>
  <text x="22" y="82" class="txt">
    <tspan class="accent">projects</tspan>
    <tspan class="muted"> → </tspan>
    <tspan>ARLO-Ai · SkillSwap2 · tozago · Bahola · GreenByte</tspan>
  </text>
  <text x="22" y="106" class="txt">
    <tspan class="accent">web</tspan>
    <tspan class="muted">      → </tspan>
    <tspan fill="#58a6ff">https://akobirqochqorov07-netizen.github.io/Portfolio</tspan>
  </text>
</svg>
'''


def main() -> None:
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    try:
        days = fetch_public_contributions(USERNAME)
        if not days:
            days = fallback_contributions()
    except Exception as exc:
        print(f"Using fallback data ({exc})")
        days = fallback_contributions()

    stats = compute_stats(days)
    (ASSETS_DIR / "contributions.svg").write_text(render_contributions_svg(days, stats), encoding="utf-8")
    (ASSETS_DIR / "whoami.svg").write_text(render_whoami_svg(stats), encoding="utf-8")
    (ASSETS_DIR / "links.svg").write_text(render_links_svg(), encoding="utf-8")
    print(f"Generated SVGs in {ASSETS_DIR} (total contributions: {stats['total']})")


if __name__ == "__main__":
    main()
