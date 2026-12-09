#!/usr/bin/env python3
"""
build_profile.py – baut den Profil-Skin (Soft-UI) aus profile.json + README.template.md.

Erzeugt in assets/:
  header.svg         Name wird einmal Schicht für Schicht "gedruckt"   (3D-Druck-Thema)
  about.svg          Kurzvorstellung mit Linien-Icons
  skills.svg         Skills als Filament-Slots / Spulen                   (3D-Druck-Thema)
  repos/<name>.svg   eine Karte pro öffentlichem Repo (automatisch)
  contributions.svg  Beitragskalender der letzten 12 Monate
  activity.svg       Aktivität im laufenden Monat (private Repos anonym)
  languages.svg      Sprachverteilung aller öffentlichen Repos
  traffic.svg        Aufrufe pro Tag (Daten aus data/traffic.json von traffic_graph.py)
  links/<n>.svg      Link-Buttons
und schreibt README.md aus der Vorlage.

Alle Grafiken haben die native Breite der README-Spalte (800 px) -> Schrift wird nicht verkleinert.
Nur Standardbibliothek. Lokal testen ohne API:  python3 scripts/build_profile.py --demo [fake_repos]
"""

import json
import os
import random
import re
import sys
import urllib.request
from datetime import date, datetime, timedelta, timezone
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CFG = json.loads((ROOT / "profile.json").read_text(encoding="utf-8"))
ASSETS = ROOT / "assets"
OWNER = os.environ.get("GITHUB_REPOSITORY_OWNER") or CFG["name"]
TOKEN = os.environ.get("GITHUB_TOKEN", "")
DEMO = "--demo" in sys.argv


# ================================================================= Design-Tokens (aus profile.json)
def mix(c1, c2, t):
    """Hex-Farben mischen: t=0 -> c1, t=1 -> c2."""
    a = [int(c1[i:i+2], 16) for i in (1, 3, 5)]
    b = [int(c2[i:i+2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(p + (q - p) * t):02x}" for p, q in zip(a, b))


def is_dark(c):
    r, g, b = (int(c[i:i+2], 16) for i in (1, 3, 5))
    return (0.299 * r + 0.587 * g + 0.114 * b) < 128


def apply_theme(t):
    """Setzt alle Design-Tokens für ein Theme (hell oder dunkel). Schatten werden aus bg abgeleitet."""
    global BG, TEXT, MUTED, ACC, SEA, ACC2, SEA2, SHD, HI, SHD_OP, HI_OP, FIL, LANG_COLS, OTHER_COL, NEUTRAL, DARK
    BG, TEXT, MUTED = t["bg"], t["text"], t["muted"]
    ACC, SEA = t["accent"], t["accent2"]               # Koralle (Hauptakzent), Meerblau (kleiner Akzent)
    DARK = is_dark(BG)
    ACC2 = mix(ACC, "#ffffff", .3)                     # helle Koralle für Verläufe
    SEA2 = mix(SEA, "#ffffff", .5) if not DARK else mix(SEA, BG, .45)
    if DARK:   # mattschwarz: tiefer schwarzer Schatten, nur ein Hauch Licht oben links (sonst "Glühen")
        SHD, SHD_OP = "#000000", .85
        HI, HI_OP = mix(BG, "#ffffff", .08), .8
        NEUTRAL = mix(BG, "#ffffff", .07)              # leere Kalenderzellen, Hintergrund-Rillen
    else:
        SHD, SHD_OP = mix(BG, "#3a4560", .35), .55
        HI, HI_OP = mix(BG, "#ffffff", .85), .95
        NEUTRAL = mix(BG, "#000000", .05)
    FIL = t["filaments"]                               # Spulenfarben der Slots
    # Sprachfarben nach Anteil: große Anteile -> Hauptfarben, Meerblau erst bei kleinen; ab Platz 8 "Other"
    LANG_COLS = [ACC, mix(TEXT, BG, .1), mix(MUTED, BG, .45), mix(ACC, "#ffffff", .55), SEA, SEA2, MUTED]
    OTHER_COL = mix(NEUTRAL, TEXT, .08)


apply_theme(CFG["theme"])
SANS = "Inter,-apple-system,BlinkMacSystemFont,Segoe UI,Helvetica,Arial,sans-serif"
MONO = "ui-monospace,SFMono-Regular,Consolas,Menlo,monospace"
W = 800

L = {
    "en": dict(about="About", slots="Filament slots", ams="AMS · {n} slots", slot="SLOT", updated="updated",
               no_desc="No description yet.", contrib="Contributions", last12="last 12 months",
               total="contributions", streak="current streak", longest="longest streak", d="{n} d",
               activity="Activity", commits_in="{c} commit{s} in {r} repositor{ies}", created="Created {n} repositor{ies}",
               private="private repository", more_private="+ {n} private", nothing="No activity yet this month.",
               languages="Languages", other="Other", traffic="Repo traffic", traffic_sub="daily views · all public repos",
               views="views", clones="clones", best="best day", since="tracked since {d}", less="Less", more="More",
               days=("Mon", "Wed", "Fri"), months=["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"],
               months_long=["January", "February", "March", "April", "May", "June", "July", "August", "September",
                            "October", "November", "December"], printing="PRINTING", done="DONE", sep=","),
    "de": dict(about="Über mich", slots="Filament-Slots", ams="AMS · {n} Slots", slot="SLOT", updated="aktualisiert",
               no_desc="Noch keine Beschreibung.", contrib="Beiträge", last12="letzte 12 Monate",
               total="Beiträge", streak="aktuelle Serie", longest="längste Serie", d="{n} T",
               activity="Aktivität", commits_in="{c} Commit{s} in {r} Repositor{ies}", created="{n} Repositor{ies} erstellt",
               private="privates Repository", more_private="+ {n} privat", nothing="Diesen Monat noch keine Aktivität.",
               languages="Sprachen", other="Sonstige", traffic="Repo-Traffic", traffic_sub="Aufrufe pro Tag · alle öffentlichen Repos",
               views="Aufrufe", clones="Klone", best="bester Tag", since="erfasst seit {d}", less="Weniger", more="Mehr",
               days=("Mo", "Mi", "Fr"), months=["Jan", "Feb", "Mär", "Apr", "Mai", "Jun", "Jul", "Aug", "Sep", "Okt", "Nov", "Dez"],
               months_long=["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September",
                            "Oktober", "November", "Dezember"], printing="DRUCKT", done="FERTIG", sep="."),
}[CFG.get("lang", "en")]
EN = CFG.get("lang", "en") == "en"


def x(s):
    return escape(str(s), quote=True)


def tw(s, size, bold=False):
    """Geschätzte Textbreite in px (keine Font-Metrik verfügbar)."""
    return len(s) * size * (0.60 if bold else 0.54)


def fmt(n):
    return f"{n:,}".replace(",", L["sep"])


def plural(n, en_s="s", de_s="s"):
    return "" if n == 1 else (en_s if EN else de_s)


# ================================================================= SVG-Grundbausteine
def defs(extra=""):
    """Filter: up = erhaben, up2 = leicht erhaben, in = eingedrückt; acc = Koralle-Verlauf."""
    return (
        "<defs>"
        f'<filter id="up" x="-40%" y="-40%" width="180%" height="180%">'
        f'<feDropShadow dx="7" dy="7" stdDeviation="8" flood-color="{SHD}" flood-opacity="{SHD_OP}"/>'
        f'<feDropShadow dx="-7" dy="-7" stdDeviation="8" flood-color="{HI}" flood-opacity="{HI_OP}"/></filter>'
        f'<filter id="up2" x="-40%" y="-40%" width="180%" height="180%">'
        f'<feDropShadow dx="3" dy="3" stdDeviation="3.5" flood-color="{SHD}" flood-opacity="{SHD_OP}"/>'
        f'<feDropShadow dx="-3" dy="-3" stdDeviation="3.5" flood-color="{HI}" flood-opacity="{HI_OP}"/></filter>'
        # Innenschatten = Form minus versetzte weichgezeichnete Form
        f'<filter id="in" x="-5%" y="-5%" width="110%" height="110%">'
        f'<feOffset dx="3" dy="3" in="SourceAlpha" result="o1"/><feGaussianBlur stdDeviation="2.5" in="o1" result="b1"/>'
        f'<feComposite in="SourceAlpha" in2="b1" operator="arithmetic" k2="1" k3="-1" result="s1"/>'
        f'<feFlood flood-color="{SHD}" flood-opacity="{min(1, SHD_OP + .2)}"/><feComposite in2="s1" operator="in" result="d"/>'
        f'<feOffset dx="-3" dy="-3" in="SourceAlpha" result="o2"/><feGaussianBlur stdDeviation="2.5" in="o2" result="b2"/>'
        f'<feComposite in="SourceAlpha" in2="b2" operator="arithmetic" k2="1" k3="-1" result="s2"/>'
        f'<feFlood flood-color="{HI}" flood-opacity="{HI_OP}"/><feComposite in2="s2" operator="in" result="l"/>'
        f'<feMerge><feMergeNode in="SourceGraphic"/><feMergeNode in="d"/><feMergeNode in="l"/></feMerge></filter>'
        f'<linearGradient id="acc" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{ACC2}"/>'
        f'<stop offset="1" stop-color="{ACC}"/></linearGradient>{extra}</defs>')


def svg(w, h, body, extra_defs="", style=""):
    """Transparente Fläche; die Karte selbst zeichnet panel()."""
    st = f"<style>{style}</style>" if style else ""
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" '
            f'font-family="{SANS}">{defs(extra_defs)}{st}{body}</svg>')


def panel(x0, y0, w, h, r=22, f="up"):
    return f'<rect x="{x0}" y="{y0}" width="{w}" height="{h}" rx="{r}" fill="{BG}" filter="url(#{f})"/>'


def label(x0, y, text, anchor="start"):
    return (f'<text x="{x0}" y="{y}" text-anchor="{anchor}" fill="{MUTED}" font-size="13" font-weight="600" '
            f'letter-spacing="2">{x(text.upper())}</text>')


def pill(x0, y0, text, size=14, padx=14, h=30):
    w = tw(text, size) + 2 * padx
    return (f'<rect x="{x0:.1f}" y="{y0}" width="{w:.1f}" height="{h}" rx="{h/2}" fill="{BG}" filter="url(#in)"/>'
            f'<text x="{x0 + w/2:.1f}" y="{y0 + h/2 + size*0.36:.1f}" text-anchor="middle" fill="{TEXT}" '
            f'font-size="{size}">{x(text)}</text>')


FADE = (".k{animation:f .5s ease backwards}@keyframes f{from{opacity:0}}"
        "@media (prefers-reduced-motion:reduce){.k{animation:none}}")


# ================================================================= Daten: GitHub
def gh(url):
    req = urllib.request.Request(url, headers={
        "Accept": "application/vnd.github+json", "User-Agent": "profile-skin",
        **({"Authorization": f"Bearer {TOKEN}"} if TOKEN else {})})
    with urllib.request.urlopen(req, timeout=30) as r:
        nxt = next((p[p.find("<")+1:p.find(">")] for p in (r.headers.get("Link") or "").split(",")
                    if 'rel="next"' in p), None)
        return json.load(r), nxt


def fetch_repos():
    repos, url = [], f"https://api.github.com/users/{OWNER}/repos?type=owner&per_page=100"
    while url:
        page, url = gh(url)
        repos += page
    for r in repos:
        r["_langs"] = gh(r["languages_url"])[0] if not r["fork"] else {}
    return repos


GQL = """query($login:String!, $from:DateTime!) {
  user(login:$login) {
    year: contributionsCollection {
      contributionCalendar { weeks { contributionDays { date contributionCount } } }
    }
    month: contributionsCollection(from:$from) {
      commitContributionsByRepository(maxRepositories:10) {
        repository { name isPrivate } contributions { totalCount }
      }
      repositoryContributions(first:10) {
        nodes { occurredAt repository { name isPrivate primaryLanguage { name } } }
      }
    }
  }
}"""


def fetch_contrib(now):
    body = json.dumps({"query": GQL, "variables": {
        "login": OWNER, "from": now.replace(day=1, hour=0, minute=0, second=0, microsecond=0).isoformat() + "Z"}})
    err = None
    # erst dein PAT (sieht private Repos), bei Fehler der Standard-Token der Action
    for tok in [t for t in (os.environ.get("TRAFFIC_TOKEN"), TOKEN) if t]:
        try:
            req = urllib.request.Request("https://api.github.com/graphql", data=body.encode(), headers={
                "Authorization": f"Bearer {tok}", "User-Agent": "profile-skin", "Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=30) as r:
                res = json.load(r)
            if res.get("errors"):
                raise RuntimeError(res["errors"][0].get("message"))
            u = res["data"]["user"]
            break
        except Exception as e:
            err = e
    else:
        raise RuntimeError(err or "kein Token")
    days = {date.fromisoformat(d["date"]): d["contributionCount"]
            for w in u["year"]["contributionCalendar"]["weeks"] for d in w["contributionDays"]}
    commits = [(c["repository"], c["contributions"]["totalCount"]) for c in u["month"]["commitContributionsByRepository"]]
    created = [(n["repository"], n["occurredAt"]) for n in u["month"]["repositoryContributions"]["nodes"]]
    return dict(days=days, commits=commits, created=created)


def load_traffic():
    """Tageswerte aus data/traffic.json (von traffic_graph.py gesammelt)."""
    f = ROOT / "data" / "traffic.json"
    if not f.exists():
        return None
    db = json.loads(f.read_text())
    views, clones = {}, {}
    for hist in db["repos"].values():
        for d, v in hist.items():
            dd = date.fromisoformat(d)
            views[dd] = views.get(dd, 0) + v.get("v", 0)
            clones[dd] = clones.get(dd, 0) + v.get("c", 0)
    return dict(views=views, clones=clones, since=date.fromisoformat(db["since"]))


# ---------------------------------------------------------------- Demo-Daten (nur --demo)
def demo_data(n_extra):
    rnd = random.Random(3)
    today = date.today()
    repos = [dict(name="makeit-wall", language="HTML", fork=False, archived=False, stargazers_count=1,
                  description="MakeIt Wall – make it yours. Turn artwork into a multi-colour SKÅDIS-compatible "
                              "pegboard wall: printable tiles, wall connectors and a ready-to-print 3MF.",
                  topics=["3d-printing", "3mf", "bambu-lab"], html_url="#", pushed_at="2026-11-29T18:48:18Z",
                  _langs={"HTML": 182000, "JavaScript": 64000, "CSS": 9000})]
    for i in range(n_extra):
        repos.append(dict(name=f"demo-{i}", language=["Kotlin", "Python", "Java"][i % 3], fork=False, archived=False,
                          stargazers_count=i, description="Demo repository " * 3, topics=["demo"], html_url="#",
                          pushed_at=f"2026-10-0{i % 9 + 1}T00:00:00Z", _langs={["Kotlin", "Python", "Java"][i % 3]: 20000}))
    R = lambda n, p=False, lang=None: dict(name=n, isPrivate=p, primaryLanguage={"name": lang} if lang else None)
    contrib = dict(days={today - timedelta(days=i): (rnd.choice([0] * 8 + [1, 2, 3, 5]) if i < 230 else 0) for i in range(371)},
                   commits=[(R("flawlessFlow"), 5), (R("a", True), 4), (R("b", True), 2)],
                   created=[(R("flawlessFlow", False, "Python"), f"{today:%Y-%m}-04T10:00:00Z"), (R("c", True), "")])
    traffic = dict(views={today - timedelta(days=i): max(0, int(rnd.gauss(14, 9))) for i in range(20)},
                   clones={today - timedelta(days=i): rnd.randint(0, 4) for i in range(20)}, since=today - timedelta(days=19))
    return repos, contrib, traffic


def pick_projects(repos):
    p = CFG["projects"]
    ok = [r for r in repos if r["name"].lower() != OWNER.lower() and r["name"] not in p.get("hide", [])
          and (p.get("include_forks") or not r["fork"])]
    key = (lambda r: r["stargazers_count"]) if p.get("sort") == "stars" else (lambda r: r["pushed_at"])
    pinned = [r for n in p.get("pin", []) for r in ok if r["name"] == n]
    rest = sorted([r for r in ok if r not in pinned], key=key, reverse=True)
    return (pinned + rest)[: p.get("max", 6)]


def language_ranking(repos):
    tot = {}
    for r in repos:
        if r["fork"] and not CFG["projects"].get("include_forks"):
            continue
        for k, v in r.get("_langs", {}).items():
            tot[k] = tot.get(k, 0) + v
    return sorted(tot.items(), key=lambda kv: -kv[1])


# ================================================================= Header (3D-Druck)
def header_svg():
    name = CFG["name"]
    H = 330
    fs = min(74, (W - 220) / (len(name) * 0.62))
    base = 172
    desc = any(c in "gjpqy" for c in name)               # Unterlängen -> mehr Druckhöhe
    top, bottom = base - fs * 0.78, base + fs * (0.24 if desc else 0.03)
    layers = 16
    lh = (bottom - top) / layers
    tw_ = tw(name, fs, True)
    xa, xb = W / 2 - tw_ / 2 - 12, W / 2 + tw_ / 2 + 12
    once = CFG.get("header_animation", "once") != "loop"
    D, PRINT = (6.5, 0.90) if once else (9.0, 0.72)
    rep = 'repeatCount="1" fill="freeze"' if once else 'repeatCount="indefinite"'
    s = PRINT / layers
    ct, cy, ch, nt, nv = ["0"], [f"{bottom:.1f}"], ["0"], [], []
    for i in range(layers):                              # Clip wächst stufenweise, Düse fährt Zickzack
        y = bottom - (i + 1) * lh
        a, b = (xa, xb) if i % 2 == 0 else (xb, xa)
        nt += [i * s, i * s + s * .93]
        nv += [f"{a:.1f},{y:.1f}", f"{b:.1f},{y:.1f}"]
        ct.append(f"{i*s+s:.4f}"); cy.append(f"{y:.1f}"); ch.append(f"{(i+1)*lh:.1f}")
    park = f"{min(xb + 34, W - 70):.1f},{base - fs*0.25:.1f}"
    nt += [PRINT + .06, 1]; nv += [park, park]
    extra = (f'<pattern id="ln" width="8" height="{lh:.2f}" patternUnits="userSpaceOnUse" y="{bottom:.1f}">'
             f'<rect width="8" height="{lh*.25:.2f}" fill="#fff" fill-opacity=".35"/></pattern>'
             # Grundwert = fertig gedruckt (für Renderer ohne Animation)
             f'<clipPath id="c"><rect x="0" y="{top:.1f}" width="{W}" height="{bottom-top:.1f}">'
             f'<animate attributeName="y" dur="{D}s" {rep} calcMode="discrete" keyTimes="{";".join(ct)}" values="{";".join(cy)}"/>'
             f'<animate attributeName="height" dur="{D}s" {rep} calcMode="discrete" keyTimes="{";".join(ct)}" values="{";".join(ch)}"/>'
             f'</rect></clipPath>')
    o = [panel(24, 24, W - 48, H - 48, 30)]
    st_txt = f'{L["printing"]} · {name}.3mf'
    sw = len(max(st_txt, f'{L["done"]} · {name}.3mf', key=len)) * 13 * 0.62 + 64
    o.append(f'<rect x="52" y="50" width="{sw:.0f}" height="32" rx="16" fill="{BG}" filter="url(#in)"/>')
    # LED: blinkt Koralle während des Drucks, danach Meerblau (= fertig)
    stop = f' end="{D}s"' if once else ""
    o.append(f'<circle cx="70" cy="66" r="5" fill="{SEA if once else ACC}"><animate attributeName="opacity" '
             f'values="1;.25;1" dur="1.4s" repeatCount="indefinite"{stop}/>'
             + (f'<set attributeName="fill" to="{ACC}" dur="{D}s"/>' if once else "") + '</circle>')
    st = f'x="84" y="70.5" fill="{MUTED}" font-family="{MONO}" font-size="13" letter-spacing="1"'
    if once:
        o.append(f'<text {st} visibility="hidden">{x(st_txt)}<set attributeName="visibility" to="visible" dur="{D}s"/></text>')
        o.append(f'<text {st}>{x(L["done"])} · {x(name)}.3mf<set attributeName="visibility" to="hidden" dur="{D}s"/></text>')
    else:
        o.append(f'<text {st}>{x(st_txt)}</text>')
    for i, c in enumerate(reversed(FIL)):                 # Filament-Punkte rechts
        o.append(f'<circle cx="{W-66-i*26}" cy="66" r="8" fill="{c}" filter="url(#up2)"/>')
    common = f'x="{W/2}" y="{base}" text-anchor="middle" font-size="{fs:.0f}" font-weight="800" letter-spacing="-1.5"'
    o.append(f'<g clip-path="url(#c)"><text {common} fill="url(#acc)">{x(name)}</text>'
             f'<text {common} fill="url(#ln)">{x(name)}</text></g>')
    o.append(f'<rect x="90" y="{bottom+10:.0f}" width="{W-180}" height="8" rx="4" fill="{BG}" filter="url(#in)"/>')
    o.append(f'<g transform="translate({park})"><animateTransform attributeName="transform" type="translate" '
             f'dur="{D}s" {rep} keyTimes="{";".join(f"{t:.4f}" for t in nt)}" values="{";".join(nv)}"/>'
             f'<rect x="-15" y="-44" width="30" height="22" rx="6" fill="{FIL[1 % len(FIL)]}"/>'
             f'<polygon points="-8,-22 8,-22 3,-3 -3,-3" fill="{MUTED}"/><circle cx="0" cy="-1" r="2.5" fill="{ACC}"/></g>')
    o.append(f'<text x="{W/2}" y="{bottom+60:.0f}" text-anchor="middle" fill="{TEXT}" font-size="20" '
             f'font-weight="500">{x(CFG.get("tagline", ""))}</text>')
    if CFG.get("status_line"):
        o.append(f'<text x="{W/2}" y="{bottom+88:.0f}" text-anchor="middle" fill="{MUTED}" font-family="{MONO}" '
                 f'font-size="14">; {x(CFG["status_line"])}</text>')
    return svg(W, H, "".join(o), extra)


# ================================================================= About
ICONS = {   # Linien-Icons um (0,0), ca. 16 px
    "school":  '<path d="M-8 -2 L0 -6 L8 -2 L0 2 Z"/><path d="M-4 0 v4 c2 2 6 2 8 0 v-4"/>',
    "phone":   '<rect x="-5" y="-8" width="10" height="16" rx="2"/><path d="M-1 5 h2"/>',
    "code":    '<path d="M-3 -6 l-5 6 5 6 M3 -6 l5 6 -5 6"/>',
    "home":    '<path d="M-7 0 L0 -7 L7 0"/><path d="M-5 -2 v8 h10 v-8"/><path d="M-1 6 v-4 h2 v4"/>',
    "printer": '<rect x="-7" y="-7" width="14" height="14" rx="2"/><path d="M-4 -3 h8 M0 -3 v4 M-4 4 h8"/>',
    "star":    '<path d="M0 -7 L2 -2 L7 -2 L3 1 L4.5 6.5 L0 3.5 L-4.5 6.5 L-3 1 L-7 -2 L-2 -2 Z"/>',
    "mail":    '<rect x="-8" y="-6" width="16" height="12" rx="2"/><path d="M-8 -5 L0 1 L8 -5"/>',
    "pin":     '<path d="M0 8 C-6 2 -6 -2 -6 -2 A6 6 0 0 1 6 -2 C6 -2 6 2 0 8 Z"/><circle cx="0" cy="-2" r="2"/>',
}


def about_svg(lines):
    H = 76 + len(lines) * 44 + 44
    o = [panel(24, 24, W - 48, H - 48), label(56, 64, L["about"])]
    for i, ln in enumerate(lines):
        y = 108 + i * 44
        o.append(f'<circle cx="74" cy="{y-6}" r="17" fill="{BG}" filter="url(#up2)"/>'
                 f'<g transform="translate(74 {y-6})" fill="none" stroke="{ACC}" stroke-width="1.8" '
                 f'stroke-linecap="round" stroke-linejoin="round">{ICONS.get(ln.get("icon"), ICONS["star"])}</g>'
                 f'<text x="104" y="{y}" fill="{TEXT}" font-size="18">{x(ln["text"])}</text>')
    return svg(W, H, "".join(o))


# ================================================================= Skills als Filament-Slots (3D-Druck)
def chips(items, maxw, size=14, padx=14, gap=8):
    out, cx, row = [], 0, 0
    for it in items:
        w = tw(it, size) + 2 * padx
        if cx and cx + w > maxw:
            row, cx = row + 1, 0
        out.append((row, cx, w, it)); cx += w + gap
    return out


def skills_svg(groups):
    cols, pad, gap = 2, 40, 28
    cw = (W - 2 * pad - gap) / cols
    rows = [groups[i:i+cols] for i in range(0, len(groups), cols)]
    rh = [150 + 40 * max(max(c[0] for c in chips(g["items"], cw - 150)) for g in r) for r in rows]
    H = 84 + sum(rh) + gap * (len(rows) - 1) + 36
    o = [label(pad, 50, L["slots"]),
         f'<text x="{W-pad}" y="50" text-anchor="end" fill="{MUTED}" font-family="{MONO}" font-size="13">'
         f'{x(L["ams"].format(n=len(groups)))}</text>']
    y0, idx = 76, 0
    for r, h in zip(rows, rh):
        rx0 = (W - (len(r) * cw + (len(r) - 1) * gap)) / 2      # letzte, halbe Reihe mittig
        for j, g in enumerate(r):
            col = FIL[idx % len(FIL)]
            x0 = rx0 + j * (cw + gap)
            o.append(panel(x0, y0, cw, h, 24))
            cx_, cy_ = x0 + 70, y0 + 72
            o.append(f'<circle cx="{cx_}" cy="{cy_}" r="44" fill="{BG}" filter="url(#up2)"/>'
                     f'<circle cx="{cx_}" cy="{cy_}" r="36" fill="{col}"/>')
            for rr in (31, 26, 21):
                o.append(f'<circle cx="{cx_}" cy="{cy_}" r="{rr}" fill="none" stroke="{"#fff" if DARK else "#000"}" stroke-opacity=".1"/>')
            o.append(f'<circle cx="{cx_}" cy="{cy_}" r="15" fill="{BG}" filter="url(#in)"/>')
            o.append(f'<g class="sp" style="animation-delay:-{idx*1.1}s">' + "".join(
                f'<rect x="{cx_-1.5}" y="{cy_-11}" width="3" height="22" rx="1.5" fill="{MUTED}" '
                f'transform="rotate({a} {cx_} {cy_})"/>' for a in (0, 60, 120)) + '</g>')
            o.append(f'<text x="{x0+136}" y="{y0+46}" fill="{MUTED}" font-family="{MONO}" font-size="12" '
                     f'letter-spacing="1">{L["slot"]} {idx+1}</text>'
                     f'<text x="{x0+136}" y="{y0+74}" fill="{TEXT}" font-size="22" font-weight="700">{x(g["slot"])}</text>')
            for row, cx, w, it in chips(g["items"], cw - 150):
                o.append(pill(x0 + 136 + cx, y0 + 92 + row * 40, it))
            idx += 1
        y0 += h + gap
    return svg(W, H, "".join(o), style=".sp{transform-box:fill-box;transform-origin:center;animation:r 6s linear infinite}"
                                       "@keyframes r{to{transform:rotate(360deg)}}"
                                       "@media (prefers-reduced-motion:reduce){.sp{animation:none}}")


# ================================================================= Projektkarte
def wrap(text, maxw, size, lines):
    words, out, cur = text.split(), [], ""
    for w_ in words:
        t = (cur + " " + w_).strip()
        if tw(t, size) <= maxw:
            cur = t
        else:
            out.append(cur); cur = w_
            if len(out) == lines:
                break
    if len(out) < lines and cur:
        out.append(cur)
    if len(out) == lines and " ".join(out) != text:
        while tw(out[-1] + " …", size) > maxw and " " in out[-1]:
            out[-1] = out[-1].rsplit(" ", 1)[0]
        out[-1] += " …"
    return out[:lines]


def repo_svg(r, lang_col):
    w, h = 392, 200
    o = [panel(16, 16, w - 32, h - 32, 24)]
    o.append(f'<rect x="38" y="38" width="48" height="48" rx="14" fill="{BG}" filter="url(#in)"/>'
             f'<rect x="49" y="49" width="26" height="26" rx="6" fill="none" stroke="{ACC}" stroke-width="2"/>'
             f'<path d="M54 69 l6 -7 5 5 4 -4 6 6" fill="none" stroke="{ACC}" stroke-width="2" stroke-linejoin="round"/>')
    name = r["name"] if tw(r["name"], 19, True) < w - 140 else r["name"][:22] + "…"
    o.append(f'<text x="100" y="58" fill="{TEXT}" font-size="19" font-weight="700">{x(name)}</text>')
    d = datetime.fromisoformat(r["pushed_at"].replace("Z", "+00:00"))
    sub = "archived" if r.get("archived") else f'{L["updated"]} {d:%d.%m.%Y}'
    o.append(f'<text x="100" y="80" fill="{MUTED}" font-size="13">{x(sub)}</text>')
    for i, ln in enumerate(wrap(r.get("description") or L["no_desc"], w - 76, 15, 2)):
        o.append(f'<text x="38" y="{116+i*22}" fill="{TEXT}" font-size="15">{x(ln)}</text>')
    fy, fx = h - 50, 38
    if r.get("language"):
        o.append(f'<circle cx="{fx+6}" cy="{fy+11}" r="6" fill="{lang_col.get(r["language"], ACC)}"/>'
                 f'<text x="{fx+19}" y="{fy+16}" fill="{TEXT}" font-size="14">{x(r["language"])}</text>')
        fx += 19 + tw(r["language"], 14) * 1.1 + 16
    o.append(f'<text x="{fx}" y="{fy+16}" fill="{TEXT}" font-size="14"><tspan fill="{SEA}">★</tspan> {r["stargazers_count"]}</text>')
    fx += 26 + tw(str(r["stargazers_count"]), 14) + 14
    for t in r.get("topics", []):
        pw = tw(t, 12) + 20
        if fx + pw > w - 30:
            break
        o.append(f'<rect x="{fx:.0f}" y="{fy}" width="{pw:.0f}" height="24" rx="12" fill="{BG}" filter="url(#up2)"/>'
                 f'<text x="{fx+pw/2:.0f}" y="{fy+16}" text-anchor="middle" fill="{ACC}" font-size="12">{x(t)}</text>')
        fx += pw + 8
    return svg(w, h, "".join(o))


# ================================================================= Heatmap (Contributions + Traffic)
def heatmap(title, sub, stats, values, since=None):
    today = datetime.now(timezone.utc).date()
    start = today - timedelta(days=today.weekday()) - timedelta(weeks=52)
    span = [start + timedelta(days=i) for i in range((today - start).days + 1)]
    vals = [values.get(d, 0) for d in span]
    nz = sorted(v for v in vals if v)
    th = [nz[min(len(nz) - 1, int(p * len(nz)))] for p in (.25, .5, .75)] if nz else [1, 2, 3]
    lv = lambda v: 0 if v <= 0 else 1 + sum(v > t for t in th)
    levels = [NEUTRAL] + [mix(BG, ACC, k) for k in (.3, .55, .8, 1.0)]
    pad, left = 48, 84
    step = (W - left - pad) / 53
    cell = step - 3
    gy = 160
    H = gy + 7 * step + 34 + 46
    o = [panel(24, 24, W - 48, H - 48), label(pad + 8, 66, title),
         f'<text x="{pad+8}" y="88" fill="{MUTED}" font-size="14">{x(sub)}</text>']
    tile = 128
    for i, (val, cap) in enumerate(stats):                # Kennzahlen; die mittlere in Meerblau
        tx = W - pad - 8 - (3 - i) * (tile + 12) + 12
        o.append(f'<rect x="{tx}" y="46" width="{tile}" height="62" rx="16" fill="{BG}" filter="url(#in)"/>'
                 f'<text x="{tx+tile/2}" y="80" text-anchor="middle" fill="{SEA if i == 1 else TEXT}" font-size="24" '
                 f'font-weight="700">{x(val)}</text>'
                 f'<text x="{tx+tile/2}" y="98" text-anchor="middle" fill="{MUTED}" font-size="12">{x(cap)}</text>')
    last = None
    for wk in range(53):
        d0 = start + timedelta(weeks=wk)
        if d0.month != last and d0.day <= 7:
            o.append(f'<text x="{left + wk*step:.1f}" y="{gy-12}" fill="{MUTED}" font-size="12">{L["months"][d0.month-1]}</text>')
            last = d0.month
    for row, n in zip((0, 2, 4), L["days"]):
        o.append(f'<text x="{left-10}" y="{gy + row*step + cell*0.85:.1f}" text-anchor="end" fill="{MUTED}" font-size="12">{n}</text>')
    for i, (d, v) in enumerate(zip(span, vals)):
        wk, row = divmod(i, 7)
        dim = ' fill-opacity=".45"' if since and d < since else ""        # vor Beginn der Aufzeichnung
        ring = f' stroke="{SEA}" stroke-width="1.6"' if d == today else ""   # heute markiert
        o.append(f'<rect class="k" style="animation-delay:{wk*15}ms" x="{left + wk*step:.1f}" y="{gy + row*step:.1f}" '
                 f'width="{cell:.1f}" height="{cell:.1f}" rx="3" fill="{levels[lv(v)]}"{dim}{ring}/>')
    fy = gy + 7 * step + 34
    if since:
        o.append(f'<text x="{left}" y="{fy}" fill="{MUTED}" font-size="12">{x(L["since"].format(d=f"{since:%d.%m.%Y}"))}</text>')
    lx = W - pad - 8 - 5 * 18 - 40
    o.append(f'<text x="{lx-8}" y="{fy}" text-anchor="end" fill="{MUTED}" font-size="12">{L["less"]}</text>')
    for j, c in enumerate(levels):
        o.append(f'<rect x="{lx + j*18}" y="{fy-11}" width="13" height="13" rx="3" fill="{c}"/>')
    o.append(f'<text x="{lx + 5*18 + 4}" y="{fy}" fill="{MUTED}" font-size="12">{L["more"]}</text>')
    return svg(W, H, "".join(o), style=FADE)


def streaks(days, today):
    longest = run = 0
    for k in sorted(days):
        run = run + 1 if days[k] > 0 else 0
        longest = max(longest, run)
    cur, d = 0, today if days.get(today, 0) > 0 else today - timedelta(days=1)
    while days.get(d, 0) > 0:
        cur, d = cur + 1, d - timedelta(days=1)
    return cur, longest


# ================================================================= Aktivität (Slider)
def activity_svg(c, now):
    commits = [cm for cm in c["commits"] if cm[1] > 0]
    pub_created = [(r, at) for r, at in c["created"] if not r["isPrivate"]]
    priv_created = len(c["created"]) - len(pub_created)
    o = [label(56, 66, f'{L["activity"]} · {L["months_long"][now.month-1]} {now.year}')]
    y = 66
    if not commits and not c["created"]:
        y += 44
        o.append(f'<text x="56" y="{y}" fill="{MUTED}" font-size="16">{x(L["nothing"])}</text>')
    if commits:
        tot = sum(n for _, n in commits)
        y += 44
        o.append(f'<text x="56" y="{y}" fill="{TEXT}" font-size="18" font-weight="600">'
                 f'{x(L["commits_in"].format(c=tot, s=plural(tot), r=len(commits), ies="ies" if len(commits) != 1 else "y"))}</text>')
        mx = max(n for _, n in commits)
        for repo, n in commits:
            y += 46
            priv = repo["isPrivate"]                        # private Repos nie mit Namen
            nm = L["private"] if priv else f'{OWNER}/{repo["name"]}'
            o.append(f'<text x="56" y="{y}" fill="{MUTED if priv else TEXT}" font-size="16"'
                     f'{" font-style=" + chr(34) + "italic" + chr(34) if priv else ""}>{x(nm)}</text>'
                     f'<text x="470" y="{y}" text-anchor="end" fill="{MUTED}" font-size="14">{n}</text>')
            tx, tw2 = 496, W - 56 - 496
            fill = tw2 * n / mx
            o.append(f'<rect x="{tx}" y="{y-11}" width="{tw2}" height="10" rx="5" fill="{BG}" filter="url(#in)"/>'
                     f'<rect x="{tx}" y="{y-11}" width="{fill:.0f}" height="10" rx="5" fill="url(#acc)"/>'
                     f'<circle cx="{tx+fill:.0f}" cy="{y-6}" r="11" fill="{BG}" filter="url(#up2)"/>'
                     f'<circle cx="{tx+fill:.0f}" cy="{y-6}" r="5" fill="{ACC}"/>')
    if c["created"]:
        n = len(c["created"])
        y += 66 if commits else 44
        o.append(f'<text x="56" y="{y}" fill="{TEXT}" font-size="18" font-weight="600">'
                 f'{x(L["created"].format(n=n, ies="ies" if n != 1 else "y"))}</text>')
        for repo, at in pub_created:
            y += 40
            lang = (repo.get("primaryLanguage") or {}).get("name")
            o.append(f'<text x="56" y="{y}" fill="{TEXT}" font-size="16">{x(OWNER)}/{x(repo["name"])}</text>')
            if lang:
                o.append(f'<circle cx="502" cy="{y-5}" r="6" fill="{ACC}"/>'
                         f'<text x="516" y="{y}" fill="{MUTED}" font-size="14">{x(lang)}</text>')
            if at:
                o.append(f'<text x="{W-56}" y="{y}" text-anchor="end" fill="{MUTED}" font-size="14">'
                         f'{datetime.fromisoformat(at.replace("Z", "+00:00")):%d.%m.}</text>')
        if priv_created:
            y += 40
            o.append(f'<text x="56" y="{y}" fill="{MUTED}" font-size="16" font-style="italic">'
                     f'{x(L["more_private"].format(n=priv_created))}</text>')
    H = y + 54
    return svg(W, H, panel(24, 24, W - 48, H - 48) + "".join(o))


# ================================================================= Sprachen
def languages_svg(ranking):
    items = list(ranking)
    if not items:
        return None
    if len(items) > len(LANG_COLS):
        items = items[:len(LANG_COLS)] + [(L["other"], sum(v for _, v in items[len(LANG_COLS):]))]
    cols = LANG_COLS[:min(len(items), len(LANG_COLS))] + ([OTHER_COL] if len(items) > len(LANG_COLS) else [])
    tot = sum(v for _, v in items)
    rows, lx = 1, 56
    for k, v in items:
        wl = tw(f"{k} {100*v/tot:.0f}%", 16) + 52
        if lx + wl > W - 56:
            rows, lx = rows + 1, 56
        lx += wl
    H = 182 + (rows - 1) * 34
    o = [panel(24, 24, W - 48, H - 48), label(56, 66, L["languages"])]
    bx, bw, by = 56, W - 112, 92
    o.append(f'<rect x="{bx}" y="{by}" width="{bw}" height="18" rx="9" fill="{BG}" filter="url(#in)"/>'
             f'<clipPath id="b"><rect x="{bx+3}" y="{by+3}" width="{bw-6}" height="12" rx="6"/></clipPath><g clip-path="url(#b)">')
    cx = bx + 3
    for i, (k, v) in enumerate(items):
        seg = (bw - 6) * v / tot
        o.append(f'<rect x="{cx:.1f}" y="{by+3}" width="{seg+.5:.1f}" height="12" fill="{cols[i]}"/>')
        cx += seg
    o.append("</g>")
    lx, ly = bx, by + 52
    for i, (k, v) in enumerate(items):
        t = f"{k} {100*v/tot:.0f}%"
        if lx + tw(t, 16) + 52 > W - 56:
            lx, ly = bx, ly + 34
        pct = f"{100*v/tot:.0f}%" if 100 * v / tot >= 1 else "<1%"
        o.append(f'<circle cx="{lx+7}" cy="{ly}" r="7" fill="{cols[i]}"/>'
                 f'<text x="{lx+22}" y="{ly+6}" fill="{TEXT}" font-size="16">{x(k)} <tspan fill="{MUTED}">{pct}</tspan></text>')
        lx += tw(t, 16) + 52
    return svg(W, H, "".join(o))


# ================================================================= Link-Buttons
def button_svg(text, primary):
    w, h = 220, 84
    if primary:   # gefüllt, wie "BUY" in der Vorlage
        b = (f'<rect x="20" y="18" width="{w-40}" height="48" rx="24" fill="url(#acc)" filter="url(#up2)"/>'
             f'<text x="{w/2}" y="48" text-anchor="middle" fill="#fff" font-size="16" font-weight="600" letter-spacing="1">{x(text.upper())}</text>')
    else:
        b = (f'<rect x="20" y="18" width="{w-40}" height="48" rx="24" fill="{BG}" filter="url(#up2)"/>'
             f'<text x="{w/2}" y="48" text-anchor="middle" fill="{ACC}" font-size="16" font-weight="600" letter-spacing="1">{x(text.upper())}</text>')
    return svg(w, h, b)


# ================================================================= README
def img(path, alt, width="100%"):
    """path zeigt auf assets/light/…; die dunkle Variante liegt gleichnamig in assets/dark/."""
    dark = path.replace("assets/light/", "assets/dark/", 1)
    return (f'<picture><source media="(prefers-color-scheme: dark)" srcset="{dark}">'
            f'<img src="{path}" alt="{x(alt)}" width="{width}"></picture>')


def build_readme(parts):
    tpl = (ROOT / "README.template.md").read_text(encoding="utf-8")
    tpl = re.sub(r"<!--.*?-->\s*", "", tpl, count=1, flags=re.S)   # Erklär-Kommentar der Vorlage entfernen
    out = []
    for ln in tpl.split("\n"):
        m = re.fullmatch(r"\s*\{\{(\w+)\}\}\s*", ln)
        if m:
            if parts.get(m.group(1)):
                out.append(parts[m.group(1)])
            continue                                       # leerer/abgeschalteter Abschnitt fällt weg
        out.append(ln)
    text = re.sub(r"\n{3,}", "\n\n", "\n".join(out)).strip() + "\n"
    return "<!-- automatisch erzeugt – bitte README.template.md / profile.json bearbeiten -->\n" + text


THEME_DIR = "light"


def write(rel, content):
    """Schreibt nach assets/<light|dark>/rel und gibt den Pfad für die README zurück."""
    p = ASSETS / THEME_DIR / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(content, encoding="utf-8")
    return f"assets/{THEME_DIR}/{rel}"


def render(repos, contrib, traffic, now, on):
    """Alle Grafiken für das aktuell gesetzte Theme bauen; liefert die README-Bausteine."""
    ranking = language_ranking(repos)
    lang_col = {k: (LANG_COLS[i] if i < len(LANG_COLS) else OTHER_COL) for i, (k, _) in enumerate(ranking)}
    parts = {"HEADER": f'<p align="center">{img(write("header.svg", header_svg()), CFG["name"])}</p>'}

    if on("about") and CFG.get("about"):
        parts["ABOUT"] = f'<p align="center">{img(write("about.svg", about_svg(CFG["about"])), "About")}</p>'
    if on("skills") and CFG.get("skills"):
        parts["SKILLS"] = f'<p align="center">{img(write("skills.svg", skills_svg(CFG["skills"])), "Skills")}</p>'
    if on("projects"):
        cards = []
        for r in pick_projects(repos):
            path = write(f'repos/{r["name"]}.svg', repo_svg(r, lang_col))
            # title = Browser-Tooltip beim Hovern (das einzige Hover, das GitHub zulässt)
            cards.append(f'<a href="{x(r["html_url"])}" title="{x(r.get("description") or r["name"])}">'
                         f'{img(path, r["name"], "49%")}</a>')
        if cards:
            parts["PROJECTS"] = '<p align="center">\n' + "\n".join(cards) + "\n</p>"
    if contrib and on("contributions"):
        today = now.date()
        cur, longest = streaks(contrib["days"], today)
        total = sum(v for d, v in contrib["days"].items() if d > today - timedelta(days=365))
        svg_ = heatmap(L["contrib"], L["last12"], [(fmt(total), L["total"]), (L["d"].format(n=cur), L["streak"]),
                                                  (L["d"].format(n=longest), L["longest"])], contrib["days"])
        parts["CONTRIBUTIONS"] = f'<p align="center">{img(write("contributions.svg", svg_), "Contributions")}</p>'
    if contrib and on("activity"):
        parts["ACTIVITY"] = f'<p align="center">{img(write("activity.svg", activity_svg(contrib, now)), "Activity")}</p>'
    if on("languages"):
        s = languages_svg(ranking)
        if s:
            parts["LANGUAGES"] = f'<p align="center">{img(write("languages.svg", s), "Languages")}</p>'
    if traffic and on("traffic"):
        yr = {d: v for d, v in traffic["views"].items() if d > now.date() - timedelta(days=371)}
        best = max(yr.values(), default=0)
        svg_ = heatmap(L["traffic"], L["traffic_sub"],
                       [(fmt(sum(yr.values())), L["views"]),
                        (fmt(sum(v for d, v in traffic["clones"].items() if d in yr)), L["clones"]),
                        (fmt(best), L["best"])], traffic["views"], since=traffic["since"])
        parts["TRAFFIC"] = f'<p align="center">{img(write("traffic.svg", svg_), "Repo traffic")}</p>'
    if on("links"):
        links = [l for l in CFG.get("links", []) if l.get("url")]
        btns = [f'<a href="{x(l["url"])}">{img(write(f"links/{i}.svg", button_svg(l["label"], i == 0)), l["label"], "220")}</a>'
                for i, l in enumerate(links)]
        if btns:
            parts["LINKS"] = '<p align="center">\n' + "\n".join(btns) + "\n</p>"

    return parts


def main():
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    sec = CFG.get("sections", {})
    on = lambda k: sec.get(k, True)
    if DEMO:
        n = int(sys.argv[sys.argv.index("--demo") + 1]) if len(sys.argv) > sys.argv.index("--demo") + 1 else 0
        repos, contrib, traffic = demo_data(n)
    else:
        repos, contrib, traffic = fetch_repos(), None, load_traffic()
        if on("contributions") or on("activity"):
            try:
                contrib = fetch_contrib(now)
            except Exception as e:
                print(f"Contributions übersprungen: {e}")

    # alles Erzeugte neu aufbauen: alte Dateien (frühere Versionen, gelöschte Repos, Links) weg
    import shutil
    ASSETS.mkdir(exist_ok=True)
    for old in ASSETS.iterdir():
        shutil.rmtree(old) if old.is_dir() else old.unlink()

    global THEME_DIR
    # dunkles Theme zuerst bauen, helles zuletzt -> README-Pfade zeigen auf light/, <picture> ergänzt dark/
    THEME_DIR = "dark"
    apply_theme(CFG.get("theme_dark", CFG["theme"]))
    render(repos, contrib, traffic, now, on)
    THEME_DIR = "light"
    apply_theme(CFG["theme"])
    parts = render(repos, contrib, traffic, now, on)

    (ROOT / "README.md").write_text(build_readme(parts), encoding="utf-8")
    print(f"ok: {len(repos)} Repos, Abschnitte: {', '.join(parts)}")


if __name__ == "__main__":
    main()
