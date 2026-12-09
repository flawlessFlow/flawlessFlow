#!/usr/bin/env python3
"""
traffic_graph.py – Repo-Traffic als Contribution-Graph fürs GitHub-Profil.

Ablauf (täglich per GitHub Action):
  1. alle öffentlichen Repos des Owners holen
  2. pro Repo /traffic/views und /traffic/clones abfragen (GitHub liefert nur 14 Tage!)
  3. in data/traffic.json einmischen  -> so wächst die Historie dauerhaft
  4. pro Theme ein SVG im Contribution-Grid-Look nach assets/ schreiben

Nur Standardbibliothek, keine pip-Installation nötig.
Lokal testen ohne Token:   python3 scripts/traffic_graph.py --demo
"""

import json
import os
import random
import sys
import urllib.error
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

# ---------------------------------------------------------------- Konfiguration
ROOT = Path(__file__).resolve().parent.parent          # Repo-Wurzel (scripts/..)
DATA_FILE = ROOT / "data" / "traffic.json"             # dauerhafte Historie
OUT_DIR = ROOT / "assets"                              # hier landen die SVGs

OWNER = os.environ.get("GITHUB_REPOSITORY_OWNER") or os.environ.get("TRAFFIC_OWNER", "")
TOKEN = os.environ.get("TRAFFIC_TOKEN", "")            # Fine-grained PAT, Administration: read
INCLUDE_FORKS = os.environ.get("INCLUDE_FORKS", "false").lower() == "true"
METRIC = os.environ.get("METRIC", "views")             # "views" oder "clones" färbt das Grid
THEMES = [t.strip() for t in os.environ.get("THEMES", "github-dark,github-light").split(",") if t.strip()]

API = "https://api.github.com"

# Farbpaletten: bg, border, text, muted, und 5 Stufen (0 = kein Traffic … 4 = viel)
PALETTES = {
    "github-dark":  dict(bg="#0d1117", border="#30363d", text="#e6edf3", muted="#7d8590",
                         levels=["#161b22", "#0e4429", "#006d32", "#26a641", "#39d353"]),
    "github-light": dict(bg="#ffffff", border="#d0d7de", text="#1f2328", muted="#656d76",
                         levels=["#ebedf0", "#9be9a8", "#40c463", "#30a14e", "#216e39"]),
    "dracula":      dict(bg="#282a36", border="#44475a", text="#f8f8f2", muted="#6272a4",
                         levels=["#343746", "#5a3f7a", "#8458b3", "#bd93f9", "#ff79c6"]),
    "tokyonight":   dict(bg="#1a1b27", border="#2a2e42", text="#c0caf5", muted="#565f89",
                         levels=["#24283b", "#1f3b63", "#2f5f9e", "#4f8fe0", "#7dcfff"]),
    "nord":         dict(bg="#2e3440", border="#3b4252", text="#eceff4", muted="#7b88a1",
                         levels=["#3b4252", "#4c566a", "#5e81ac", "#81a1c1", "#88c0d0"]),
    "sunset":       dict(bg="#1c1117", border="#3a2430", text="#fbe9e7", muted="#a1887f",
                         levels=["#2a1a22", "#6d2a3a", "#b23a48", "#f2734b", "#fcbf49"]),
}

# ---- Kopplung an den Profil-Skin: Theme "profile" + Sprache kommen aus profile.json
PROFILE = {}
if (ROOT / "profile.json").exists():
    PROFILE = json.loads((ROOT / "profile.json").read_text(encoding="utf-8"))


def _mix(c1, c2, t):
    """Hex-Farben mischen: t=0 -> c1, t=1 -> c2."""
    a = [int(c1[i:i+2], 16) for i in (1, 3, 5)]
    b = [int(c2[i:i+2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(x + (y - x) * t):02x}" for x, y in zip(a, b))


if PROFILE.get("theme", {}).get("card"):          # nur beim alten Theme-Format; neues Design baut build_profile.py
    _t = PROFILE["theme"]
    _acc = _t["filaments"][0]                           # erste Filamentfarbe = Traffic-Farbe
    PALETTES["profile"] = dict(bg=_t["card"], border=_t["border"], text=_t["text"], muted=_t["muted"],
                               levels=[_mix(_t["card"], _t["border"], .7)] +
                                      [_mix(_t["card"], _acc, k) for k in (.3, .55, .8, 1.0)])

LANG = PROFILE.get("lang", os.environ.get("UI_LANG", "de"))
LBL = {
    "de": dict(title="Repo-Traffic", views="Aufrufe", clones="Klone", best="Bester Tag",
               sub="{m} pro Tag über alle öffentlichen Repos · letzte 12 Monate",
               since="erfasst seit {d}", repos="{n} Repos", top="Top", less="Weniger", more="Mehr",
               days=("Mo", "Mi", "Fr"), sep=".",
               months=["Jan", "Feb", "Mär", "Apr", "Mai", "Jun", "Jul", "Aug", "Sep", "Okt", "Nov", "Dez"]),
    "en": dict(title="Repo traffic", views="Views", clones="Clones", best="Best day",
               sub="{m} per day across all public repos · last 12 months",
               since="tracked since {d}", repos="{n} repos", top="Top", less="Less", more="More",
               days=("Mon", "Wed", "Fri"), sep=",",
               months=["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]),
}[LANG]


# ---------------------------------------------------------------- GitHub-API
def gh_get(url):
    """GET auf die GitHub-API, gibt (json, next_url) zurück."""
    req = urllib.request.Request(url, headers={
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "traffic-graph",
        **({"Authorization": f"Bearer {TOKEN}"} if TOKEN else {}),
    })
    with urllib.request.urlopen(req, timeout=30) as r:
        # Pagination steckt im Link-Header: <...>; rel="next"
        nxt = None
        for part in (r.headers.get("Link") or "").split(","):
            if 'rel="next"' in part:
                nxt = part[part.find("<") + 1:part.find(">")]
        return json.load(r), nxt


def list_public_repos(owner):
    """Alle öffentlichen Repos, die dem Owner gehören (Forks optional)."""
    repos, url = [], f"{API}/users/{owner}/repos?type=owner&per_page=100"
    while url:
        page, url = gh_get(url)
        repos += [r["name"] for r in page
                  if not r["private"] and (INCLUDE_FORKS or not r["fork"])]
    return repos


def fetch_traffic(owner, repo):
    """Views + Clones der letzten 14 Tage als {datum: {v, u, c}}."""
    days = {}
    for kind, key in (("views", "views"), ("clones", "clones")):
        data, _ = gh_get(f"{API}/repos/{owner}/{repo}/traffic/{kind}?per=day")
        for e in data.get(key, []):
            d = e["timestamp"][:10]                          # "2026-12-01T00:00:00Z" -> Datum
            slot = days.setdefault(d, {"v": 0, "u": 0, "c": 0})
            if kind == "views":
                slot["v"], slot["u"] = e["count"], e["uniques"]
            else:
                slot["c"] = e["count"]
    return days


# ---------------------------------------------------------------- Historie
def load_db():
    if DATA_FILE.exists():
        return json.loads(DATA_FILE.read_text())
    # Erster Lauf: die API liefert schon 14 Tage rückwirkend, also gilt das als Startpunkt
    return {"since": (date.today() - timedelta(days=13)).isoformat(), "repos": {}}


def merge(db, repo, days):
    """Neue 14 Tage einmischen. Überschreiben ist richtig: GitHub liefert für
    jeden Tag im Fenster den aktuellen Stand (heute ist z.B. noch unvollständig)."""
    hist = db["repos"].setdefault(repo, {})
    for d, vals in days.items():
        hist[d] = vals


def daily_totals(db, metric_key):
    """Summe über alle Repos pro Tag -> {date: int}."""
    tot = {}
    for hist in db["repos"].values():
        for d, vals in hist.items():
            tot[d] = tot.get(d, 0) + vals.get(metric_key, 0)
    return tot


# ---------------------------------------------------------------- Rendering
def levels_for(values):
    """Schwellwerte wie bei GitHub: Quartile der Tage mit Traffic > 0."""
    nz = sorted(v for v in values if v > 0)
    if not nz:
        return [1, 2, 3]
    q = lambda p: nz[min(len(nz) - 1, int(p * len(nz)))]
    return [q(0.25), q(0.5), q(0.75)]


def level(v, th):
    if v <= 0:
        return 0
    return 1 + sum(v > t for t in th)                       # 1..4


def fmt(n):
    """12345 -> '12.345' (de) bzw. '12,345' (en)."""
    return f"{n:,}".replace(",", LBL["sep"])


def render_svg(db, theme):
    p = PALETTES.get(theme, PALETTES["github-dark"])
    mkey = "c" if METRIC == "clones" else "v"
    totals = daily_totals(db, mkey)
    views, clones = daily_totals(db, "v"), daily_totals(db, "c")
    since = date.fromisoformat(db.get("since", date.today().isoformat()))

    # Grid: 53 Wochen, Wochen beginnen am Montag, letzte Spalte = aktuelle Woche
    today = datetime.now(timezone.utc).date()
    start = today - timedelta(days=today.weekday()) - timedelta(weeks=52)
    year_days = [start + timedelta(days=i) for i in range((today - start).days + 1)]
    year_keys = [d.isoformat() for d in year_days]
    th = levels_for([totals.get(k, 0) for k in year_keys])

    # Kennzahlen für den Kopfbereich (nur im sichtbaren Jahr)
    sum_v = sum(views.get(k, 0) for k in year_keys)
    sum_c = sum(clones.get(k, 0) for k in year_keys)
    best_k = max(year_keys, key=lambda k: totals.get(k, 0))
    best_v = totals.get(best_k, 0)
    top_repo = max(db["repos"].items(),
                   key=lambda kv: sum(x.get(mkey, 0) for d, x in kv[1].items() if d in set(year_keys)),
                   default=(None, {}))[0]

    # Geometrie
    cell, gap = 14, 3                                  # ergibt ~960 px Breite, passend zu den Profil-Karten
    step = cell + gap
    left, top = 44, 96                                     # Platz für Wochentage / Header
    W = left + 53 * step + 18
    H = top + 7 * step + 50

    out = []
    a = out.append
    a(f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" '
      f'font-family="-apple-system,BlinkMacSystemFont,Segoe UI,Helvetica,Arial,sans-serif">')
    # Sanftes Einblenden Spalte für Spalte (CSS läuft auch in <img>-SVGs)
    # "backwards" statt Start-Opacity 0: Renderer ohne Animation zeigen die Zellen trotzdem
    a("<style>.c{animation:f .5s ease backwards}"
      "@keyframes f{from{opacity:0}}"
      "@media (prefers-reduced-motion:reduce){.c{animation:none}}</style>")
    a(f'<rect x=".5" y=".5" width="{W-1}" height="{H-1}" rx="10" fill="{p["bg"]}" stroke="{p["border"]}"/>')

    # Header: Titel + drei Kennzahlen
    label = LBL["clones"] if METRIC == "clones" else LBL["views"]
    a(f'<text x="20" y="32" fill="{p["text"]}" font-size="16" font-weight="600">{LBL["title"]}</text>')
    a(f'<text x="20" y="50" fill="{p["muted"]}" font-size="11">{LBL["sub"].format(m=label)}</text>')
    stats = [(fmt(sum_v), LBL["views"]), (fmt(sum_c), LBL["clones"]),
             (fmt(best_v), f'{LBL["best"]} ({best_k[8:10]}.{best_k[5:7]}.)' if best_v else LBL["best"])]
    sx = W - 20
    for val, cap in reversed(stats):                       # rechtsbündig von rechts nach links
        a(f'<text x="{sx}" y="34" text-anchor="end" fill="{p["text"]}" font-size="18" font-weight="700">{val}</text>')
        a(f'<text x="{sx}" y="50" text-anchor="end" fill="{p["muted"]}" font-size="10">{cap}</text>')
        sx -= 96

    # Monatsbeschriftung oben: immer wenn in einer Spalte ein neuer Monat beginnt
    last_m = None
    for w in range(53):
        d0 = start + timedelta(weeks=w)
        if d0.month != last_m and d0.day <= 7:
            a(f'<text x="{left + w*step}" y="{top-8}" fill="{p["muted"]}" font-size="10">{LBL["months"][d0.month-1]}</text>')
            last_m = d0.month

    # Wochentage links (Mo, Mi, Fr – wie GitHub nur jede zweite Zeile)
    for row, name in zip((0, 2, 4), LBL["days"]):
        a(f'<text x="{left-8}" y="{top + row*step + 11}" text-anchor="end" fill="{p["muted"]}" font-size="9">{name}</text>')

    # Die Zellen
    for i, d in enumerate(year_days):
        w, row = divmod(i, 7)
        k = d.isoformat()
        v = totals.get(k, 0)
        lv = level(v, th)
        # Tage vor Beginn der Aufzeichnung: gedimmt, damit klar ist "keine Daten" ≠ "0 Aufrufe"
        dim = ' fill-opacity=".35"' if d < since else ""
        a(f'<rect class="c" style="animation-delay:{w*18}ms" x="{left + w*step}" y="{top + row*step}" '
          f'width="{cell}" height="{cell}" rx="2" fill="{p["levels"][lv]}"{dim}>'
          f'<title>{d.strftime("%d.%m.%Y")}: {fmt(v)} {label}</title></rect>')

    # Footer: Info links, Legende rechts
    fy = top + 7 * step + 26
    info = LBL["since"].format(d=since.strftime('%d.%m.%Y')) + " · " + LBL["repos"].format(n=len(db['repos']))
    if top_repo:
        info += f" · {LBL['top']}: {top_repo}"
    a(f'<text x="{left}" y="{fy}" fill="{p["muted"]}" font-size="10">{info}</text>')
    lx = W - 18 - 5 * step - 44
    a(f'<text x="{lx-6}" y="{fy}" text-anchor="end" fill="{p["muted"]}" font-size="10">{LBL["less"]}</text>')
    for j, col in enumerate(p["levels"]):
        a(f'<rect x="{lx + j*step}" y="{fy-9}" width="{cell}" height="{cell}" rx="2" fill="{col}"/>')
    a(f'<text x="{lx + 5*step + 2}" y="{fy}" fill="{p["muted"]}" font-size="10">{LBL["more"]}</text>')

    a("</svg>")
    return "\n".join(out)


# ---------------------------------------------------------------- Demo-Daten
def demo_db():
    """Zufällige, aber realistisch aussehende Daten für eine Vorschau."""
    rnd = random.Random(42)
    today = date.today()
    db = {"since": (today - timedelta(days=300)).isoformat(), "repos": {}}
    for name, base in (("skadis-wall-generator", 14), ("localscan", 6), ("pluto27", 3), ("dotfiles", 1)):
        hist = {}
        for i in range(300):
            d = today - timedelta(days=i)
            spike = 8 if rnd.random() < 0.03 else 1           # gelegentliche Reddit-Spitzen
            v = max(0, int(rnd.gauss(base, base * 0.8) * spike)) if rnd.random() > 0.25 else 0
            hist[d.isoformat()] = {"v": v, "u": max(0, v // 3), "c": v // 7}
        db["repos"][name] = hist
    return db


# ---------------------------------------------------------------- main
def main():
    demo = "--demo" in sys.argv
    if demo:
        db = demo_db()
    else:
        if not (OWNER and TOKEN):
            sys.exit("TRAFFIC_TOKEN und GITHUB_REPOSITORY_OWNER (oder TRAFFIC_OWNER) müssen gesetzt sein.")
        db = load_db()
        for repo in list_public_repos(OWNER):
            try:
                merge(db, repo, fetch_traffic(OWNER, repo))
                print(f"ok   {repo}")
            except urllib.error.HTTPError as e:
                # 403 = Token hat für dieses Repo kein Administration:read -> überspringen
                print(f"skip {repo}: HTTP {e.code}")
        DATA_FILE.parent.mkdir(parents=True, exist_ok=True)
        DATA_FILE.write_text(json.dumps(db, indent=1, sort_keys=True))

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for theme in THEMES:
        path = OUT_DIR / f"traffic-{theme}.svg"
        path.write_text(render_svg(db, theme))
        print(f"svg  {path.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
