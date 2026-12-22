#!/usr/bin/env python3
"""Generate custom dark-theme GitHub analytics SVGs (commit stream, language bar, productive time WIB)."""

from __future__ import annotations

import datetime as dt
import json
import math
import os
import sys
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parent.parent
ASSETS_DIR = ROOT / "assets"

BG = "#0d1117"
BORDER = "#2b4558"
GRID = "#21262d"
TEXT = "#e6edf3"
MUTED = "#8b949e"
CYAN = "#38bdf8"
ORANGE = "#ff6b2b"
WIB = dt.timezone(dt.timedelta(hours=7))


def graphql(query: str, variables: dict, token: str) -> dict:
    payload = json.dumps({"query": query, "variables": variables}).encode("utf-8")
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=payload,
        headers={
            "Authorization": f"bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": "kallwann1-analytics-generator",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    if "errors" in data:
        raise RuntimeError(f"GraphQL errors: {data['errors']}")
    return data["data"]


def fetch_github_data(username: str, token: str) -> tuple[list[tuple[str, int]], list[dict], int, list[int]]:
    now = dt.datetime.now(dt.timezone.utc)
    start = now - dt.timedelta(days=30)

    query = """
    query($login: String!, $from: DateTime!, $to: DateTime!) {
      user(login: $login) {
        contributionsCollection(from: $from, to: $to) {
          contributionCalendar {
            weeks {
              contributionDays {
                date
                contributionCount
              }
            }
          }
        }
        repositories(first: 100, ownerAffiliations: OWNER, isFork: false, privacy: PUBLIC) {
          totalCount
          nodes {
            languages(first: 10, orderBy: {field: SIZE, direction: DESC}) {
              edges {
                size
                node {
                  name
                  color
                }
              }
            }
            defaultBranchRef {
              target {
                ... on Commit {
                  history(first: 100) {
                    nodes {
                      committedDate
                    }
                  }
                }
              }
            }
          }
        }
      }
    }
    """
    data = graphql(
        query,
        {
            "login": username,
            "from": start.strftime("%Y-%m-%dT00:00:00Z"),
            "to": now.strftime("%Y-%m-%dT23:59:59Z"),
        },
        token,
    )
    user = data["user"]
    days: list[tuple[str, int]] = []
    for week in user["contributionsCollection"]["contributionCalendar"]["weeks"]:
        for d in week["contributionDays"]:
            days.append((d["date"], int(d["contributionCount"])))
    days = days[-30:]

    lang_totals: dict[str, dict] = {}
    hour_counts = [0] * 24
    repos_node = user["repositories"]
    repo_count = int(repos_node["totalCount"])
    for repo in repos_node["nodes"]:
        if not repo:
            continue
        if repo.get("languages"):
            for edge in repo["languages"]["edges"]:
                size = int(edge["size"])
                name = edge["node"]["name"]
                color = edge["node"]["color"] or CYAN
                if name not in lang_totals:
                    lang_totals[name] = {"name": name, "color": color, "size": 0}
                lang_totals[name]["size"] += size
        branch_ref = repo.get("defaultBranchRef") or {}
        target = branch_ref.get("target") or {}
        history = target.get("history") or {}
        for commit in history.get("nodes") or []:
            ts = commit.get("committedDate") if commit else None
            if ts:
                parsed = dt.datetime.fromisoformat(ts.replace("Z", "+00:00")).astimezone(WIB)
                hour_counts[parsed.hour] += 1

    langs = sorted(lang_totals.values(), key=lambda item: item["size"], reverse=True)
    return days, langs, repo_count, hour_counts


def catmull_rom_path(points: list[tuple[float, float]]) -> str:
    if not points:
        return ""
    if len(points) == 1:
        x, y = points[0]
        return f"M {x:.2f},{y:.2f}"
    parts = [f"M {points[0][0]:.2f},{points[0][1]:.2f}"]
    min_y = min(p[1] for p in points)
    max_y = max(p[1] for p in points)
    for i in range(len(points) - 1):
        p0 = points[i - 1] if i > 0 else points[i]
        p1 = points[i]
        p2 = points[i + 1]
        p3 = points[i + 2] if i + 2 < len(points) else points[i + 1]
        c1x = p1[0] + (p2[0] - p0[0]) / 6.0
        c1y = max(min_y, min(max_y, p1[1] + (p2[1] - p0[1]) / 6.0))
        c2x = p2[0] - (p3[0] - p1[0]) / 6.0
        c2y = max(min_y, min(max_y, p2[1] - (p3[1] - p1[1]) / 6.0))
        parts.append(f"C {c1x:.2f},{c1y:.2f} {c2x:.2f},{c2y:.2f} {p2[0]:.2f},{p2[1]:.2f}")
    return " ".join(parts)


def render_commit_stream_svg(days: list[tuple[str, int]]) -> str:
    width, height = 820, 260
    pad_left, pad_right, pad_top, pad_bottom = 52, 28, 52, 50
    plot_w = width - pad_left - pad_right
    plot_h = height - pad_top - pad_bottom
    baseline_y = pad_top + plot_h

    total = sum(c for _, c in days)
    raw_max = max((c for _, c in days), default=0)
    tick_step = max(1, math.ceil(max(raw_max, 4) / 4 / 5) * 5) if raw_max >= 10 else max(1, math.ceil(max(raw_max, 4) / 4))
    y_max = tick_step * 4

    n = len(days)
    step_x = plot_w / max(n - 1, 1)
    pts: list[tuple[float, float]] = []
    for idx, (_, count) in enumerate(days):
        x = pad_left + idx * step_x
        y = baseline_y - (count / y_max) * plot_h
        pts.append((x, y))

    line_d = catmull_rom_path(pts)
    area_d = f"{line_d} L {pts[-1][0]:.2f},{baseline_y:.2f} L {pts[0][0]:.2f},{baseline_y:.2f} Z" if pts else ""

    grid_lines: list[str] = []
    for t in range(5):
        val = t * tick_step
        y = baseline_y - (val / y_max) * plot_h
        grid_lines.append(
            f'<line x1="{pad_left}" y1="{y:.2f}" x2="{width - pad_right}" y2="{y:.2f}" '
            f'stroke="{GRID}" stroke-width="1" stroke-dasharray="3,4" />'
        )
        grid_lines.append(
            f'<text x="{pad_left - 10}" y="{y + 4:.2f}" text-anchor="end" '
            f'font-family="ui-monospace, SFMono-Regular, Menlo, Consolas, monospace" '
            f'font-size="11" fill="{MUTED}">{val}</text>'
        )

    x_labels: list[str] = []
    label_indices = sorted(set(list(range(0, n, 5)) + ([n - 1] if n > 0 else [])))
    for idx in label_indices:
        if idx < n - 1 and (n - 1 - idx) < 3:
            continue
        date_str = days[idx][0]
        label = dt.date.fromisoformat(date_str).strftime("%b %d")
        x = pts[idx][0]
        x_labels.append(
            f'<text x="{x:.2f}" y="{baseline_y + 20}" text-anchor="middle" '
            f'font-family="ui-monospace, SFMono-Regular, Menlo, Consolas, monospace" '
            f'font-size="11" fill="{MUTED}">{escape(label)}</text>'
        )

    dots = [
        f'<circle cx="{x:.2f}" cy="{y:.2f}" r="3.2" fill="{ORANGE}" stroke="{BG}" stroke-width="1.2">'
        f'<title>{escape(days[i][0])}: {days[i][1]} contributions</title></circle>'
        for i, (x, y) in enumerate(pts)
        if days[i][1] > 0
    ]

    summary = f"last {n} days · {total} contribution{'s' if total != 1 else ''}"

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-label="Commit stream">
  <defs>
    <linearGradient id="areaGrad" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="{CYAN}" stop-opacity="0.30" />
      <stop offset="100%" stop-color="{CYAN}" stop-opacity="0.01" />
    </linearGradient>
    <filter id="lineGlow" x="-5%" y="-20%" width="110%" height="140%">
      <feGaussianBlur stdDeviation="2.5" result="blur" />
      <feMerge>
        <feMergeNode in="blur" />
        <feMergeNode in="SourceGraphic" />
      </feMerge>
    </filter>
  </defs>
  <rect x="0.75" y="0.75" width="{width - 1.5}" height="{height - 1.5}" rx="12" fill="{BG}" stroke="{BORDER}" stroke-width="1.5" />
  <text x="{width / 2:.0f}" y="30" text-anchor="middle" font-family="ui-monospace, SFMono-Regular, Menlo, Consolas, monospace" font-size="14" font-weight="700" letter-spacing="1" fill="{TEXT}">commit stream</text>
  {"".join(grid_lines)}
  <path d="{area_d}" fill="url(#areaGrad)" />
  <path d="{line_d}" fill="none" stroke="{CYAN}" stroke-width="2.4" stroke-linejoin="round" stroke-linecap="round" filter="url(#lineGlow)" />
  {"".join(dots)}
  {"".join(x_labels)}
  <text x="{width - pad_right}" y="{height - 12}" text-anchor="end" font-family="ui-monospace, SFMono-Regular, Menlo, Consolas, monospace" font-size="11" fill="{MUTED}">{escape(summary)}</text>
</svg>
"""


def render_top_languages_svg(langs: list[dict], repo_count: int) -> str:
    width = 820
    pad_x = 28
    bar_y = 26
    bar_h = 12
    bar_w = width - pad_x * 2

    top_langs = langs[:8]
    total_size = sum(item["size"] for item in top_langs) or 1
    rows = max(1, math.ceil(len(top_langs) / 2))
    legend_top = bar_y + bar_h + 30
    row_h = 26
    height = legend_top + rows * row_h + 26

    segments: list[str] = []
    curr_x = float(pad_x)
    for i, item in enumerate(top_langs):
        seg_w = (item["size"] / total_size) * bar_w
        if i == len(top_langs) - 1:
            seg_w = max(0.0, (pad_x + bar_w) - curr_x)
        segments.append(
            f'<rect x="{curr_x:.2f}" y="{bar_y}" width="{seg_w:.2f}" height="{bar_h}" fill="{escape(item["color"])}" />'
        )
        curr_x += seg_w

    legend_items: list[str] = []
    col_w = bar_w / 2.0
    for i, item in enumerate(top_langs):
        col = i % 2
        row = i // 2
        x = pad_x + col * col_w
        y = legend_top + row * row_h
        pct = (item["size"] / total_size) * 100.0
        legend_items.append(
            f'<circle cx="{x + 6:.1f}" cy="{y - 4:.1f}" r="5" fill="{escape(item["color"])}" />'
            f'<text x="{x + 20:.1f}" y="{y}" font-family="ui-monospace, SFMono-Regular, Menlo, Consolas, monospace" '
            f'font-size="12.5" fill="{TEXT}">{escape(item["name"])} '
            f'<tspan fill="{MUTED}">{pct:.2f}%</tspan></text>'
        )

    if not top_langs:
        legend_items.append(
            f'<text x="{pad_x}" y="{legend_top}" font-family="ui-monospace, SFMono-Regular, Menlo, Consolas, monospace" '
            f'font-size="12.5" fill="{MUTED}">No public repository language data yet.</text>'
        )

    summary = f"across {repo_count} public repo{'s' if repo_count != 1 else ''}"

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-label="Top languages">
  <defs>
    <clipPath id="langBarClip">
      <rect x="{pad_x}" y="{bar_y}" width="{bar_w}" height="{bar_h}" rx="5" ry="5" />
    </clipPath>
  </defs>
  <rect x="0.75" y="0.75" width="{width - 1.5}" height="{height - 1.5}" rx="12" fill="{BG}" stroke="{BORDER}" stroke-width="1.5" />
  <rect x="{pad_x}" y="{bar_y}" width="{bar_w}" height="{bar_h}" rx="5" ry="5" fill="{GRID}" />
  <g clip-path="url(#langBarClip)">
    {"".join(segments)}
  </g>
  {"".join(legend_items)}
  <text x="{width - pad_x}" y="{height - 12}" text-anchor="end" font-family="ui-monospace, SFMono-Regular, Menlo, Consolas, monospace" font-size="11" fill="{MUTED}">{escape(summary)}</text>
</svg>
"""


def render_productive_time_svg(hour_counts: list[int]) -> str:
    width, height = 820, 235
    pad_left, pad_right, pad_top, pad_bottom = 36, 36, 52, 54
    plot_w = width - pad_left - pad_right
    plot_h = height - pad_top - pad_bottom
    baseline_y = pad_top + plot_h

    total = sum(hour_counts)
    max_count = max(hour_counts) if hour_counts else 0
    peak_hour = hour_counts.index(max_count) if max_count > 0 else 0
    scale_max = max(max_count, 1)

    slot_w = plot_w / 24.0
    bar_w = max(10.0, slot_w - 8.0)

    bars: list[str] = []
    labels: list[str] = []
    for hr in range(24):
        count = hour_counts[hr]
        x = pad_left + hr * slot_w + (slot_w - bar_w) / 2.0
        bar_h = (count / scale_max) * plot_h if count > 0 else 4.0
        y = baseline_y - bar_h
        if count == 0:
            fill = GRID
            opacity = "0.8"
        elif hr == peak_hour:
            fill = ORANGE
            opacity = "1.0"
        else:
            fill = CYAN
            opacity = f"{0.45 + 0.55 * (count / scale_max):.2f}"
        bars.append(
            f'<rect x="{x:.2f}" y="{y:.2f}" width="{bar_w:.2f}" height="{bar_h:.2f}" '
            f'rx="3" ry="3" fill="{fill}" opacity="{opacity}">'
            f'<title>{hr:02d}:00 WIB — {count} commit{"s" if count != 1 else ""}</title></rect>'
        )
        if hr % 3 == 0 or hr == 23:
            labels.append(
                f'<text x="{x + bar_w / 2.0:.2f}" y="{baseline_y + 18}" text-anchor="middle" '
                f'font-family="ui-monospace, SFMono-Regular, Menlo, Consolas, monospace" '
                f'font-size="10.5" fill="{MUTED}">{hr:02d}</text>'
            )

    summary = (
        f"most active around {peak_hour:02d}:00 WIB · {total} recent commit{'s' if total != 1 else ''}"
        if total > 0
        else "no public commit timestamps yet"
    )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-label="Productive coding hours (WIB)">
  <rect x="0.75" y="0.75" width="{width - 1.5}" height="{height - 1.5}" rx="12" fill="{BG}" stroke="{BORDER}" stroke-width="1.5" />
  <text x="{width / 2:.0f}" y="30" text-anchor="middle" font-family="ui-monospace, SFMono-Regular, Menlo, Consolas, monospace" font-size="14" font-weight="700" letter-spacing="1" fill="{TEXT}">productive time (WIB / UTC+7)</text>
  <line x1="{pad_left}" y1="{baseline_y:.2f}" x2="{width - pad_right}" y2="{baseline_y:.2f}" stroke="{GRID}" stroke-width="1" />
  {"".join(bars)}
  {"".join(labels)}
  <text x="{width - pad_right}" y="{height - 12}" text-anchor="end" font-family="ui-monospace, SFMono-Regular, Menlo, Consolas, monospace" font-size="11" fill="{MUTED}">{escape(summary)}</text>
</svg>
"""


def run_self_test() -> int:
    today = dt.date(2026, 12, 22)
    sample_counts = [
        2, 1, 0, 4, 1, 0, 5, 3, 1, 0,
        0, 2, 0, 1, 0, 0, 2, 1, 0, 0,
        0, 0, 0, 14, 18, 12, 0, 0, 2, 1,
    ]
    days = [((today - dt.timedelta(days=29 - i)).isoformat(), c) for i, c in enumerate(sample_counts)]
    langs = [
        {"name": "PHP", "color": "#4F5D95", "size": 45000},
        {"name": "Blade", "color": "#f7523f", "size": 32000},
        {"name": "Java", "color": "#b07219", "size": 28000},
        {"name": "JavaScript", "color": "#f1e05a", "size": 9500},
        {"name": "CSS", "color": "#663399", "size": 4200},
    ]
    hours = [0, 0, 1, 0, 0, 0, 0, 2, 5, 6, 8, 4, 2, 3, 6, 5, 4, 7, 11, 14, 10, 8, 4, 2]
    stream_svg = render_commit_stream_svg(days)
    lang_svg = render_top_languages_svg(langs, 4)
    prod_svg = render_productive_time_svg(hours)

    for label, svg in (("commit-stream", stream_svg), ("top-languages", lang_svg), ("productive-time", prod_svg)):
        ET.fromstring(svg)
        assert "<svg" in svg and "</svg>" in svg, f"{label} missing svg wrapper"
    print("SELF_TEST_OK")
    return 0


def main() -> int:
    if "--self-test" in sys.argv:
        return run_self_test()

    token = os.environ.get("GITHUB_TOKEN", "").strip()
    username = os.environ.get("USERNAME", "Kallwann1").strip() or "Kallwann1"
    if not token:
        print("Error: GITHUB_TOKEN environment variable is required.", file=sys.stderr)
        return 1

    try:
        days, langs, repo_count, hour_counts = fetch_github_data(username, token)
    except urllib.error.HTTPError as exc:
        print(f"GitHub API HTTP error: {exc.code} {exc.reason}", file=sys.stderr)
        return 1

    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    (ASSETS_DIR / "commit-stream.svg").write_text(render_commit_stream_svg(days), encoding="utf-8")
    (ASSETS_DIR / "top-languages.svg").write_text(render_top_languages_svg(langs, repo_count), encoding="utf-8")
    (ASSETS_DIR / "productive-time.svg").write_text(render_productive_time_svg(hour_counts), encoding="utf-8")
    print(
        f"Generated analytics SVGs for {username} "
        f"({sum(c for _, c in days)} contributions, {len(langs)} languages, {sum(hour_counts)} recent commits)."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
