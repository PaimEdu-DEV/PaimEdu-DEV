"""Generate assets/activity.svg from public GitHub data (no third-party services)."""
import json
import os
import re
import sys
import base64
import urllib.request
from collections import Counter
from datetime import date
from html import escape

USER = os.environ.get("GH_USER", "PaimEdu-DEV")
TOKEN = os.environ.get("GITHUB_TOKEN")
OUT = sys.argv[1] if len(sys.argv) > 1 else "assets/activity.svg"

# Eduardo Paim visual identity: preto, papel and lima, Anton + B612 Mono
BG, WHITE, GRAY, LINE, LIMA = "#10110F", "#F4F4ED", "#A3A69A", "#2A2C27", "#D1FF12"
LEVELS = ["#1E201C", "#3B4513", "#66800F", "#9CC411", LIMA]
SHADES = [LIMA, "#F4F4ED", "#A3A69A", "#6B6E63", "#3A3C36"]
TITLE = "Anton, Impact, 'Arial Narrow', sans-serif"
MONO = "'B612 Mono', ui-monospace, SFMono-Regular, Consolas, monospace"
FONTS = os.path.join(os.path.dirname(OUT) or ".", "fonts")


def font_face(family, file):
    """Embed the kit's WOFF2 so the card keeps its typography inside an <img>."""
    path = os.path.join(FONTS, file)
    if not os.path.exists(path):
        return ""
    data = base64.b64encode(open(path, "rb").read()).decode()
    return f"@font-face{{font-family:'{family}';src:url(data:font/woff2;base64,{data}) format('woff2')}}"


def get(url, api=False):
    headers = {"User-Agent": "profile-activity-svg"}
    if api:
        headers["Accept"] = "application/vnd.github+json"
        if TOKEN:
            headers["Authorization"] = f"Bearer {TOKEN}"
    with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=30) as r:
        return r.read().decode("utf-8")


def contributions():
    html = get(f"https://github.com/users/{USER}/contributions")
    cells = {}
    for td in re.finditer(r"<td[^>]*ContributionCalendar-day[^>]*>", html):
        tag = td.group(0)
        d = re.search(r'data-date="([\d-]+)"', tag)
        lvl = re.search(r'data-level="(\d)"', tag)
        cid = re.search(r'id="([^"]+)"', tag)
        if d and lvl and cid:
            cells[cid.group(1)] = [date.fromisoformat(d.group(1)), int(lvl.group(1)), 0]
    for tip in re.finditer(r'<tool-tip[^>]*for="([^"]+)"[^>]*>([^<]*)</tool-tip>', html):
        if tip.group(1) in cells:
            m = re.match(r"([\d,]+) contribution", tip.group(2))
            cells[tip.group(1)][2] = int(m.group(1).replace(",", "")) if m else 0
    days = sorted(cells.values())
    if len(days) < 300:
        raise SystemExit("contribution calendar not parsed; keeping previous SVG")
    return days


def languages():
    repos = json.loads(get(f"https://api.github.com/users/{USER}/repos?per_page=100&type=owner", api=True))
    total = Counter()
    for r in repos:
        if r["fork"] or r["name"] == USER:
            continue
        total.update(json.loads(get(r["languages_url"], api=True)))
    # markup, scripts and Linguist misdetections (e.g. Smalltalk) are not "languages used"
    for noise in ("HTML", "CSS", "Batchfile", "Dockerfile", "Shell", "PowerShell", "Smalltalk"):
        total.pop(noise, None)
    return len([r for r in repos if not r["fork"]]), total.most_common(5)


def streaks(days):
    longest = run = 0
    for _, _, n in days:
        run = run + 1 if n else 0
        longest = max(longest, run)
    current = 0
    for i, (_, _, n) in enumerate(reversed(days)):
        if n:
            current += 1
        elif i > 0:  # today may still be empty
            break
    return current, longest


def build(days, repo_count, langs):
    W, PAD = 840, 40
    total = sum(n for *_, n in days)
    active = sum(1 for *_, n in days if n)
    current, longest = streaks(days)
    o = []
    o.append(f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="360" viewBox="0 0 {W} 360" '
             f'role="img" aria-label="Atividade de {USER} no GitHub: {total} contribuições no último ano">')
    o.append(f'<style>{font_face("Anton", "anton.woff2")}{font_face("B612 Mono", "b612-mono.woff2")}'
             f'text{{font-family:{MONO}}}.k{{fill:{GRAY};font-size:11px;letter-spacing:.3px}}'
             f'.v{{fill:{WHITE};font-family:{TITLE};font-size:40px;letter-spacing:-.5px}}'
             f'.l{{fill:{GRAY};font-size:11px;letter-spacing:.3px;text-transform:uppercase}}</style>')
    o.append(f'<rect width="{W}" height="360" rx="16" fill="{BG}"/>')
    o.append(f'<rect x="0.5" y="0.5" width="{W-1}" height="359" rx="16" fill="none" stroke="{LINE}"/>')
    o.append(f'<g fill="{LIMA}" transform="translate({PAD} 39) skewX(-25)">'
             f'<rect x="4" width="4" height="10"/><rect x="11" width="4" height="10"/><rect x="18" width="4" height="10"/></g>')
    o.append(f'<text x="{PAD+32}" y="48" class="k">ATIVIDADE · ÚLTIMOS 12 MESES</text>')
    o.append(f'<text x="{W-PAD}" y="48" class="k" text-anchor="end">ATUALIZADO EM {date.today():%d.%m.%Y}</text>')

    metrics = [(f"{total:,}".replace(",", "."), "contribuições"), (str(active), "dias ativos"),
               (str(longest), "maior sequência, dias"), (str(repo_count), "repositórios públicos")]
    col = (W - 2 * PAD) / 4
    lima_style = f' style="fill:{LIMA}"'
    for i, (v, label) in enumerate(metrics):
        x = PAD + i * col
        o.append(f'<text x="{x}" y="104" class="v" transform="skewX(-8)" transform-origin="{x} 104"'
                 f'{lima_style if i == 0 else ""}>{escape(v)}</text>')
        o.append(f'<text x="{x}" y="128" class="l">{escape(label)}</text>')

    # heatmap: weeks as columns, Sunday on top
    cell, gap, top = 11, 3, 152
    first = days[0][0]
    offset = (first.weekday() + 1) % 7
    weeks = (len(days) + offset + 6) // 7
    left = PAD + ((W - 2 * PAD) - (weeks * (cell + gap) - gap)) / 2
    for idx, (d, lvl, n) in enumerate(days):
        k = idx + offset
        x, y = left + (k // 7) * (cell + gap), top + (k % 7) * (cell + gap)
        o.append(f'<rect x="{x:.1f}" y="{y}" width="{cell}" height="{cell}" rx="2" fill="{LEVELS[lvl]}">'
                 f'<title>{n} em {d:%d/%m/%Y}</title></rect>')

    # languages: thin stacked bar + legend
    y = 278
    o.append(f'<text x="{PAD}" y="{y}" class="k">LINGUAGENS MAIS USADAS · REPOSITÓRIOS PÚBLICOS</text>')
    shades = SHADES
    s = sum(b for _, b in langs) or 1
    x, bw = PAD, W - 2 * PAD
    for i, (name, b) in enumerate(langs):
        w = bw * b / s
        o.append(f'<rect x="{x:.1f}" y="{y+14}" width="{max(w-2,1):.1f}" height="6" rx="3" fill="{shades[i]}"/>')
        x += w
    lx = PAD
    for i, (name, b) in enumerate(langs):
        label = f"{name} {100*b/s:.0f}%"
        o.append(f'<rect x="{lx}" y="{y+36}" width="8" height="8" rx="2" fill="{shades[i]}"/>')
        o.append(f'<text x="{lx+14}" y="{y+44}" class="l">{escape(label)}</text>')
        lx += 14 + len(label) * 7.2 + 24
    o.append("</svg>")
    return "\n".join(o)


if __name__ == "__main__":
    days = contributions()
    count, langs = languages()
    svg = build(days, count, langs)
    os.makedirs(os.path.dirname(OUT) or ".", exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        f.write(svg + "\n")
    print(f"wrote {OUT}")
