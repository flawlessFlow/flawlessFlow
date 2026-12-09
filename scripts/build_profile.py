#!/usr/bin/env python3
"""
build_profile.py – baut den kompletten Profil-Skin aus profile.json + README.template.md.

Erzeugt (alles in assets/):
  header.svg          animierter "Druck": dein Name wird Schicht für Schicht gedruckt
  skills.svg          AMS-Slots als Filamentspulen, Inhalt aus profile.json -> skills
  repos/<name>.svg    eine Karte pro Repo, automatisch aus deinen öffentlichen Repos
  languages.svg       Sprachverteilung aller öffentlichen Repos als Filament-Balken
  footer.svg          Purge-Line als Abschluss
und schreibt README.md aus der Vorlage.

Neue Repos erscheinen beim nächsten Lauf von selbst. Nur Standardbibliothek.
Lokal testen ohne API:  python3 scripts/build_profile.py --demo [anzahl_fake_repos]
"""

import json
import os
import re
import sys
import urllib.request
from datetime import datetime, timezone
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CFG = json.loads((ROOT / "profile.json").read_text(encoding="utf-8"))
ASSETS = ROOT / "assets"
OWNER = os.environ.get("GITHUB_REPOSITORY_OWNER") or CFG["name"]
TOKEN = os.environ.get("GITHUB_TOKEN", "")              # Standard-Token der Action reicht (nur öffentliche Daten)

T = CFG["theme"]
FIL = T["filaments"]                                    # die "AMS"-Farben, ziehen sich durch alle Grafiken
SANS = "-apple-system,BlinkMacSystemFont,Segoe UI,Helvetica,Arial,sans-serif"
MONO = "ui-monospace,SFMono-Regular,Consolas,Menlo,monospace"
W = 1000                                                # Breite aller Vollbreite-Grafiken

# Texte in den Grafiken – Sprache über profile.json -> "lang"
L = {
    "en": dict(printing="PRINTING", done="DONE", filaments="Loaded filaments", slots="AMS · {n} slots", slot="SLOT",
               updated="updated", no_desc="No description yet.", mix="Material mix", other="Other",
               end="; end of print – thanks for stopping by",
               contrib="Contributions", contrib_sub="commits, PRs, issues & reviews · last 12 months",
               total="contributions", streak="current streak", longest="longest streak", days="{n} d",
               created_commits="Created {c} commit{s} in {r} repositor{ies}", commits="{n} commit{s}",
               created_repos="Created {n} repositor{ies}", private_repo="private repository",
               more_private="+ {n} private", nothing="No activity yet this month.",
               less="Less", more="More", weekdays=("Mon", "Wed", "Fri"),
               months=["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"],
               months_long=["January","February","March","April","May","June","July","August",
                            "September","October","November","December"]),
    "de": dict(printing="DRUCKT", done="FERTIG", filaments="Geladene Filamente", slots="AMS · {n} Slots", slot="SLOT",
               updated="aktualisiert", no_desc="Noch keine Beschreibung.", mix="Materialmix", other="Sonstige",
               end="; Druck beendet – danke fürs Vorbeischauen",
               contrib="Beiträge", contrib_sub="Commits, PRs, Issues & Reviews · letzte 12 Monate",
               total="Beiträge", streak="aktuelle Serie", longest="längste Serie", days="{n} T",
               created_commits="{c} Commit{s} in {r} Repositor{ies}", commits="{n} Commit{s}",
               created_repos="{n} Repositor{ies} erstellt", private_repo="privates Repository",
               more_private="+ {n} privat", nothing="Diesen Monat noch keine Aktivität.",
               less="Weniger", more="Mehr", weekdays=("Mo", "Mi", "Fr"),
               months=["Jan","Feb","Mär","Apr","Mai","Jun","Jul","Aug","Sep","Okt","Nov","Dez"],
               months_long=["Januar","Februar","März","April","Mai","Juni","Juli","August",
                            "September","Oktober","November","Dezember"]),
}[CFG.get("lang", "en")]


def x(s):
    """XML-escapen – Repo-Beschreibungen können <, & usw. enthalten."""
    return escape(str(s), quote=True)


def tw(s, size, bold=False):
    """Grobe Textbreite in px (keine echte Font-Metrik im Skript verfügbar)."""
    return len(s) * size * (0.60 if bold else 0.54)


def card(w, h, extra=""):
    """Gemeinsamer Kartenrahmen + <svg>-Kopf."""
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" '
            f'font-family="{SANS}">{extra}'
            f'<rect x=".5" y=".5" width="{w-1}" height="{h-1}" rx="12" fill="{T["card"]}" stroke="{T["border"]}"/>')


# ================================================================= GitHub-Daten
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
    for r in repos:                                      # Sprach-Bytes pro Repo für den Materialmix
        r["_langs"] = gh(r["languages_url"])[0] if not r["fork"] else {}
    return repos


def demo_repos(n_extra):
    """Echtes makeit-wall + beliebig viele Fake-Repos, um zu sehen, ob das Layout mitwächst."""
    base = [dict(name="makeit-wall", language="HTML", fork=False, archived=False, stargazers_count=1,
                 description="Browser tool that turns any artwork into a multicolour Skådis pegboard "
                             "wall – printable tiles, connectors and a ready-to-print 3MF for Bambu Studio.",
                 topics=["3d-printing", "3mf", "bambu-lab", "skadis", "multicolor", "generator"],
                 html_url="https://github.com/flawlessFlow/makeit-wall", pushed_at="2026-11-29T18:48:18Z",
                 _langs={"HTML": 182000, "JavaScript": 64000, "CSS": 9000})]
    fake = [("localscan", "Kotlin", "Privacy-first document scanner for Android – no INTERNET permission.",
             {"Kotlin": 90000}), ("ha-dashboards", "YAML", "My Home Assistant dashboards & automations.",
             {"YAML": 20000, "Python": 4000}), ("gls2ods", "Python", None, {"Python": 12000}),
            ("ogcode-clone", "JavaScript", "Spiral vase-mode G-code generator in the browser with a "
             "Three.js preview and 16 pattern algorithms.", {"JavaScript": 70000, "HTML": 8000}),
            ("prog2-java", "Java", "Exercises for Programmieren II.", {"Java": 30000})]
    for i, (n, lang, d, langs) in enumerate(fake[:n_extra]):
        base.append(dict(name=n, language=lang, fork=False, archived=False, stargazers_count=i,
                         description=d, topics=["demo"], html_url="#", pushed_at=f"2026-1{i%2}-0{i+1}T00:00:00Z",
                         _langs=langs))
    return base


def pick_projects(repos):
    """Welche Repos als Karte erscheinen: gepinnte zuerst, dann automatisch sortiert."""
    p = CFG["projects"]
    ok = [r for r in repos
          if r["name"].lower() != OWNER.lower()            # das Profil-Repo selbst nicht zeigen
          and r["name"] not in p.get("hide", [])
          and (p.get("include_forks") or not r["fork"])]
    key = (lambda r: r["stargazers_count"]) if p.get("sort") == "stars" else (lambda r: r["pushed_at"])
    pinned = [r for n in p.get("pin", []) for r in ok if r["name"] == n]
    rest = sorted([r for r in ok if r not in pinned], key=key, reverse=True)
    return (pinned + rest)[: p.get("max", 6)]


# ================================================================= Header
def header_svg():
    name = CFG["name"]
    H = 270
    fs = min(96, (W - 160) / (len(name) * 0.62))        # Schriftgröße passt sich der Namenslänge an
    base = 158                                          # Grundlinie des Namens
    desc = any(c in "gjpqy" for c in name)              # Unterlängen? sonst keine Luftschichten drucken
    top, bottom = base - fs * 0.78, base + fs * (0.24 if desc else 0.03)
    layers = 16
    lh = (bottom - top) / layers                        # Schichthöhe
    tw_ = tw(name, fs, True)
    xa, xb = W / 2 - tw_ / 2 - 14, W / 2 + tw_ / 2 + 14 # Weg der Düse links <-> rechts
    # "once" (Standard): einmal drucken, dann stehen bleiben; "loop": endlos wiederholen
    once = CFG.get("header_animation", "once") != "loop"
    D, PRINT = (6.5, 0.90) if once else (9.0, 0.72)    # Dauer in s, Anteil davon fürs Drucken
    REP = 'repeatCount="1" fill="freeze"' if once else 'repeatCount="indefinite"'   # freeze = Endzustand halten

    # --- Animationswerte vorberechnen: Clip wächst stufenweise, Düse fährt Schicht für Schicht
    s = PRINT / layers
    clip_t, clip_y, clip_h = ["0"], [f"{bottom:.1f}"], ["0"]
    noz_t, noz_v = [], []
    for i in range(layers):
        y = bottom - (i + 1) * lh                       # Oberkante der gerade gedruckten Schicht
        a, b = (xa, xb) if i % 2 == 0 else (xb, xa)     # Zickzack
        t0 = i * s
        noz_t += [t0, t0 + s * 0.93]
        noz_v += [f"{a:.1f},{y:.1f}", f"{b:.1f},{y:.1f}"]
        clip_t.append(f"{t0 + s:.4f}")
        clip_y.append(f"{y:.1f}")
        clip_h.append(f"{(i + 1) * lh:.1f}")
    noz_t += [PRINT + 0.06, 1]                          # nach dem Druck rechts neben dem Namen parken
    park = f"{min(xb + 40, W - 40):.1f},{top + 10:.1f}"
    noz_v += [park, park]
    kt = ";".join(f"{t:.4f}" for t in noz_t)

    # Mehrfarbiger Verlauf mit harten Kanten = Druck mit 4 AMS-Farben
    stops = "".join(f'<stop offset="{i/len(FIL):.3f}" stop-color="{c}"/><stop offset="{(i+1)/len(FIL):.3f}" stop-color="{c}"/>'
                    for i, c in enumerate(FIL))

    o = [card(W, H,
        f'<defs>'
        f'<linearGradient id="g" x1="{xa+14}" x2="{xb-14}" gradientUnits="userSpaceOnUse">{stops}</linearGradient>'
        # Schichtlinien: dunkle Streifen im Abstand der Schichthöhe, über den Text gelegt
        f'<pattern id="ln" width="8" height="{lh:.2f}" patternUnits="userSpaceOnUse" y="{bottom:.1f}">'
        f'<rect width="8" height="{lh*0.22:.2f}" fill="#000" fill-opacity=".28"/></pattern>'
        f'<pattern id="dots" width="22" height="22" patternUnits="userSpaceOnUse">'
        f'<circle cx="11" cy="11" r="1" fill="{T["border"]}"/></pattern>'
        # Grundwert = voll sichtbar -> ohne Animation (z. B. Vorschau) sieht man den fertigen Druck
        f'<clipPath id="c"><rect x="0" y="{top:.1f}" width="{W}" height="{bottom-top:.1f}">'
        f'<animate attributeName="y" dur="{D}s" {REP} calcMode="discrete" '
        f'keyTimes="{";".join(clip_t)}" values="{";".join(clip_y)}"/>'
        f'<animate attributeName="height" dur="{D}s" {REP} calcMode="discrete" '
        f'keyTimes="{";".join(clip_t)}" values="{";".join(clip_h)}"/></rect></clipPath>'
        f'</defs>')]
    o.append(f'<rect x="1" y="1" width="{W-2}" height="{H-2}" rx="12" fill="url(#dots)"/>')  # Druckbett-Textur

    # Statusleiste oben wie am Drucker-Display
    # LED blinkt während des Drucks; bei "once" danach dauerhaft an
    stop = f' end="{D}s"' if once else ""
    o.append(f'<circle cx="28" cy="34" r="5" fill="{FIL[0]}"><animate attributeName="opacity" '
             f'values="1;.25;1" dur="1.6s" repeatCount="indefinite"{stop}/></circle>')
    status = f'font-family="{MONO}" font-size="12" letter-spacing="1" fill="{T["muted"]}"'
    if once:
        # Grundzustand = FERTIG (für Renderer ohne Animation); während des Drucks steht DRUCKT da
        o.append(f'<text x="42" y="38" {status} visibility="hidden">{L["printing"]}  ·  {x(name)}.3mf'
                 f'<set attributeName="visibility" to="visible" begin="0s" dur="{D}s"/></text>')
        o.append(f'<text x="42" y="38" {status}>{L["done"]}  ·  {x(name)}.3mf'
                 f'<set attributeName="visibility" to="hidden" begin="0s" dur="{D}s"/></text>')
    else:
        o.append(f'<text x="42" y="38" {status}>{L["printing"]}  ·  {x(name)}.3mf</text>')
    for i, c in enumerate(FIL):                          # AMS-Farbpunkte rechts
        o.append(f'<circle cx="{W-28-i*18}" cy="34" r="6" fill="{FIL[len(FIL)-1-i]}" stroke="{T["card"]}" stroke-width="2"/>')

    # Der Name: Farbe + Schichtlinien, beide im wachsenden Clip
    common = f'x="{W/2}" y="{base}" text-anchor="middle" font-size="{fs:.0f}" font-weight="800" letter-spacing="-1"'
    o.append(f'<g clip-path="url(#c)"><text {common} fill="url(#g)">{x(name)}</text>'
             f'<text {common} fill="url(#ln)">{x(name)}</text></g>')

    # Druckplatte
    o.append(f'<rect x="60" y="{bottom+8:.1f}" width="{W-120}" height="3" rx="1.5" fill="{T["border"]}"/>')

    # Düse: Heizblock + Spitze, Spitze sitzt auf (0,0)
    # Grundposition = Parkplatz, damit die Düse auch ohne Animation sinnvoll steht
    o.append(f'<g transform="translate({park})"><animateTransform attributeName="transform" type="translate" '
             f'dur="{D}s" {REP} keyTimes="{kt}" values="{";".join(noz_v)}"/>'
             f'<rect x="-15" y="-46" width="30" height="22" rx="3" fill="{T["muted"]}"/>'
             f'<rect x="-15" y="-46" width="30" height="5" rx="2" fill="{FIL[1]}"/>'
             f'<polygon points="-8,-24 8,-24 3,-3 -3,-3" fill="#c9d1d9"/>'
             f'<circle cx="0" cy="-1" r="2.2" fill="{FIL[0]}"/></g>')

    # Untertitel
    o.append(f'<text x="{W/2}" y="{bottom+48:.0f}" text-anchor="middle" fill="{T["text"]}" font-size="17">{x(CFG["tagline"])}</text>')
    o.append(f'<text x="{W/2}" y="{bottom+74:.0f}" text-anchor="middle" fill="{T["muted"]}" font-family="{MONO}" '
             f'font-size="12">; {x(CFG.get("status_line", ""))}</text>')
    o.append("</svg>")
    return "".join(o)


# ================================================================= Skills als AMS-Spulen
def chips_layout(items, maxw, size=12, padx=9, gap=6):
    """Chips zeilenweise umbrechen -> [(zeile, x, breite, text)]."""
    out, cx, row = [], 0, 0
    for it in items:
        w = tw(it, size) + 2 * padx
        if cx and cx + w > maxw:
            row, cx = row + 1, 0
        out.append((row, cx, w, it))
        cx += w + gap
    return out


def skills_svg():
    groups = CFG["skills"]
    cols = min(4, len(groups))
    pad, gap = 24, 16
    cw = (W - 2 * pad - (cols - 1) * gap) / cols
    # Höhe pro Reihe = Spule + Titel + so viele Chip-Zeilen wie nötig
    rows = [groups[i:i + cols] for i in range(0, len(groups), cols)]
    row_h = [176 + 28 * max(max((c[0] for c in chips_layout(g["items"], cw - 24)), default=0) for g in r)
             for r in rows]
    H = 24 + sum(row_h) + gap * (len(rows) - 1) + 24     # Titel steht als Überschrift im README

    o = [card(W, H, "<style>.sp{transform-box:fill-box;transform-origin:center;"
                    "animation:r 6s linear infinite}@keyframes r{to{transform:rotate(360deg)}}"
                    "@media (prefers-reduced-motion:reduce){.sp{animation:none}}</style>")]
    y0 = 24
    idx = 0
    for r, rh in zip(rows, row_h):
        # unvollständige letzte Reihe mittig setzen
        rx0 = (W - (len(r) * cw + (len(r) - 1) * gap)) / 2
        for j, g in enumerate(r):
            col = FIL[idx % len(FIL)]
            cx0 = rx0 + j * (cw + gap)
            mid = cx0 + cw / 2
            o.append(f'<rect x="{cx0}" y="{y0}" width="{cw}" height="{rh}" rx="10" fill="{T["bg"]}" stroke="{T["border"]}"/>')
            o.append(f'<text x="{cx0+12}" y="{y0+20}" fill="{T["muted"]}" font-family="{MONO}" font-size="10">'
                     f'{L["slot"]} {idx+1}</text>')
            # Spule: Flansch, aufgewickeltes Filament mit Wicklungen, drehende Nabe
            sy = y0 + 62
            o.append(f'<circle cx="{mid}" cy="{sy}" r="40" fill="{T["card"]}" stroke="{T["border"]}" stroke-width="2"/>')
            o.append(f'<circle cx="{mid}" cy="{sy}" r="33" fill="{col}"/>')
            for rr in (29, 25, 21):
                o.append(f'<circle cx="{mid}" cy="{sy}" r="{rr}" fill="none" stroke="#000" stroke-opacity=".18"/>')
            o.append(f'<circle cx="{mid}" cy="{sy}" r="15" fill="{T["bg"]}"/>')
            o.append(f'<g class="sp" style="animation-delay:-{idx*1.3}s">'
                     + "".join(f'<rect x="{mid-1.5}" y="{sy-14}" width="3" height="28" rx="1.5" fill="{T["border"]}" '
                               f'transform="rotate({a} {mid} {sy})"/>' for a in (0, 60, 120))
                     + f'<circle cx="{mid}" cy="{sy}" r="5" fill="{T["muted"]}"/></g>')
            # Filamentfaden läuft aus der Spule nach rechts oben (Deko)
            o.append(f'<path d="M{mid+30},{sy-14} C{mid+50},{sy-40} {cx0+cw-20},{y0+30} {cx0+cw-12},{y0+14}" '
                     f'fill="none" stroke="{col}" stroke-width="2" stroke-linecap="round" opacity=".7"/>')
            o.append(f'<text x="{mid}" y="{y0+128}" text-anchor="middle" fill="{T["text"]}" font-size="15" '
                     f'font-weight="600">{x(g["slot"])}</text>')
            # Chips zentriert pro Zeile
            ch = chips_layout(g["items"], cw - 24)
            for rown in sorted({c[0] for c in ch}):
                line = [c for c in ch if c[0] == rown]
                lw = line[-1][1] + line[-1][2]
                off = mid - lw / 2
                for _, cx, w, it in line:
                    yy = y0 + 142 + rown * 28
                    o.append(f'<rect x="{off+cx:.1f}" y="{yy}" width="{w:.1f}" height="22" rx="11" fill="{col}" '
                             f'fill-opacity=".14" stroke="{col}" stroke-opacity=".45"/>')
                    o.append(f'<text x="{off+cx+w/2:.1f}" y="{yy+15}" text-anchor="middle" fill="{T["text"]}" '
                             f'font-size="12">{x(it)}</text>')
            idx += 1
        y0 += rh + gap
    o.append("</svg>")
    return "".join(o)


# ================================================================= Repo-Karten
def wrap(text, maxw, size, lines):
    """Wortweise umbrechen, letzte Zeile mit … kürzen."""
    words, out, cur = text.split(), [], ""
    for w_ in words:
        t = (cur + " " + w_).strip()
        if tw(t, size) <= maxw:
            cur = t
        else:
            out.append(cur)
            cur = w_
            if len(out) == lines:
                break
    if len(out) < lines and cur:
        out.append(cur)
    if len(out) == lines and " ".join(out) != text:
        while tw(out[-1] + " …", size) > maxw and " " in out[-1]:
            out[-1] = out[-1].rsplit(" ", 1)[0]
        out[-1] += " …"
    return out[:lines]


STAR = "M8 .25a.75.75 0 0 1 .673.418l1.882 3.815 4.21.612a.75.75 0 0 1 .416 1.279l-3.046 2.97.719 4.192a.75.75 0 0 1-1.088.791L8 12.347l-3.766 1.98a.75.75 0 0 1-1.088-.79l.72-4.194L.818 6.374a.75.75 0 0 1 .416-1.28l4.21-.611L7.327.668A.75.75 0 0 1 8 .25Z"


def repo_svg(r, col):
    w, h = 490, 160
    o = [card(w, h)]
    o.append(f'<rect x="1" y="12" width="5" height="{h-24}" rx="2.5" fill="{col}"/>')     # Filament-Streifen
    # kleine Spule als Repo-Icon
    o.append(f'<circle cx="34" cy="34" r="11" fill="{col}"/><circle cx="34" cy="34" r="4" fill="{T["card"]}"/>')
    name = r["name"] if tw(r["name"], 18, True) < w - 150 else r["name"][:28] + "…"
    o.append(f'<text x="54" y="40" fill="{T["text"]}" font-size="18" font-weight="700">{x(name)}</text>')
    if r.get("archived"):
        o.append(f'<text x="{w-20}" y="40" text-anchor="end" fill="{T["muted"]}" font-size="11">archived</text>')
    else:
        d = datetime.fromisoformat(r["pushed_at"].replace("Z", "+00:00"))
        o.append(f'<text x="{w-20}" y="40" text-anchor="end" fill="{T["muted"]}" font-size="11">'
                 f'{L["updated"]} {d.strftime("%d.%m.%Y")}</text>')
    desc = r.get("description") or L["no_desc"]
    for i, line in enumerate(wrap(desc, w - 50, 13, 3)):
        o.append(f'<text x="24" y="{70+i*19}" fill="{T["muted"]}" font-size="13">{x(line)}</text>')
    # Fußzeile: Sprache, Sterne, Topics (so viele wie passen)
    fy, fx = h - 24, 24
    if r.get("language"):
        o.append(f'<circle cx="{fx+5}" cy="{fy-4}" r="5" fill="{col}"/>'
                 f'<text x="{fx+15}" y="{fy}" fill="{T["text"]}" font-size="12">{x(r["language"])}</text>')
        fx += 30 + tw(r["language"], 12) * 1.1
    o.append(f'<path d="{STAR}" fill="{T["muted"]}" transform="translate({fx},{fy-12}) scale(.8)"/>'
             f'<text x="{fx+17}" y="{fy}" fill="{T["text"]}" font-size="12">{r["stargazers_count"]}</text>')
    fx += 34 + tw(str(r["stargazers_count"]), 12) * 1.1
    for t in r.get("topics", []):
        cw_ = tw(t, 11) + 14
        if fx + cw_ > w - 16:
            break
        o.append(f'<rect x="{fx}" y="{fy-15}" width="{cw_:.1f}" height="20" rx="10" fill="{col}" fill-opacity=".14"/>'
                 f'<text x="{fx+cw_/2:.1f}" y="{fy-1}" text-anchor="middle" fill="{col}" font-size="11">{x(t)}</text>')
        fx += cw_ + 6
    o.append("</svg>")
    return "".join(o)


# ================================================================= Sprachen
def languages_svg(repos):
    tot = {}
    for r in repos:
        if r["fork"] and not CFG["projects"].get("include_forks"):
            continue
        for k, v in r.get("_langs", {}).items():
            tot[k] = tot.get(k, 0) + v
    s = sum(tot.values())
    if not s:
        return None
    top = sorted(tot.items(), key=lambda kv: -kv[1])
    items = top[:7]
    if len(top) > 7:                                     # Rest zusammenfassen
        items.append((L["other"], sum(v for _, v in top[7:])))
    # Farben: erst die 4 Filamente, dann abgedunkelte Varianten
    cols = FIL + [c + "99" for c in FIL]
    H = 112
    o = [card(W, H)]
    bx, bw, by = 24, W - 48, 24
    o.append(f'<clipPath id="b"><rect x="{bx}" y="{by}" width="{bw}" height="14" rx="7"/></clipPath><g clip-path="url(#b)">')
    cx = bx
    for i, (k, v) in enumerate(items):
        seg = bw * v / s
        o.append(f'<rect x="{cx:.1f}" y="{by}" width="{seg+1:.1f}" height="14" fill="{cols[i % len(cols)]}"/>')
        cx += seg
    o.append("</g>")
    # Legende in Spalten
    lx, ly = bx, 70
    for i, (k, v) in enumerate(items):
        label = f"{k}  {100*v/s:.1f} %"
        wlab = tw(label, 13) + 34
        if lx + wlab > W - 24:
            lx, ly = bx, ly + 24
        o.append(f'<circle cx="{lx+6}" cy="{ly-4}" r="6" fill="{cols[i % len(cols)]}"/>'
                 f'<text x="{lx+18}" y="{ly}" fill="{T["text"]}" font-size="13">{x(k)} '
                 f'<tspan fill="{T["muted"]}">{100*v/s:.1f} %</tspan></text>')
        lx += wlab + 10
    o[0] = o[0].replace(f'height="{H}" viewBox="0 0 {W} {H}"', f'height="{ly+22}" viewBox="0 0 {W} {ly+22}"')
    o[0] = o[0].replace(f'height="{H-1}"', f'height="{ly+21}"')
    o.append("</svg>")
    return "".join(o)


# ================================================================= Contributions & Aktivität
# Ersatz für GitHubs eigenen Kalender + "Contribution activity" – im Skin-Stil.
# Token: TRAFFIC_TOKEN (dein PAT, sieht auch private Repos) – sonst GITHUB_TOKEN (nur öffentlich).
# Private Repos werden NIE mit Namen gezeigt, nur als Anzahl.

GQL = """query($login:String!, $from:DateTime!) {
  user(login:$login) {
    year: contributionsCollection {
      contributionCalendar { totalContributions weeks { contributionDays { date contributionCount } } }
    }
    month: contributionsCollection(from:$from) {
      commitContributionsByRepository(maxRepositories:10) {
        repository { name isPrivate url } contributions { totalCount }
      }
      repositoryContributions(first:10) {
        nodes { occurredAt repository { name isPrivate url primaryLanguage { name } } }
      }
    }
  }
}"""


def gql(tok, now):
    body = json.dumps({"query": GQL, "variables": {
        "login": OWNER, "from": now.replace(day=1, hour=0, minute=0, second=0, microsecond=0).isoformat() + "Z"}})
    req = urllib.request.Request("https://api.github.com/graphql", data=body.encode(), headers={
        "Authorization": f"Bearer {tok}", "User-Agent": "profile-skin", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        res = json.load(r)
    if res.get("errors"):
        raise RuntimeError(res["errors"][0].get("message"))
    return res["data"]["user"]


def fetch_contrib():
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    err = None
    # erst dein PAT (zählt private Repos mit), bei Fehler der Standard-Token der Action
    for tok in [t for t in (os.environ.get("TRAFFIC_TOKEN"), TOKEN) if t]:
        try:
            u = gql(tok, now)
            break
        except Exception as e:
            err = e
    else:
        raise RuntimeError(err or "kein Token")
    days = {d["date"]: d["contributionCount"]
            for w in u["year"]["contributionCalendar"]["weeks"] for d in w["contributionDays"]}
    commits = [(c["repository"], c["contributions"]["totalCount"]) for c in u["month"]["commitContributionsByRepository"]]
    created = [(n["repository"], n["occurredAt"]) for n in u["month"]["repositoryContributions"]["nodes"]]
    return dict(days=days, commits=commits, created=created, now=now)


def demo_contrib():
    """Sieht ungefähr aus wie dein echtes Profil (Stand Dez 2026)."""
    import random
    from datetime import timedelta
    rnd, now = random.Random(7), datetime.now(timezone.utc).replace(tzinfo=None)
    days = {}
    for i in range(371):
        d = (now - timedelta(days=i)).date()
        days[d.isoformat()] = rnd.choice([0] * 9 + [1, 2, 3, 5, 8]) if i < 230 else 0
    R = lambda n, p=False, lang=None: dict(name=n, isPrivate=p, url="#", primaryLanguage={"name": lang} if lang else None)
    return dict(days=days, now=now,
                commits=[(R("flawlessFlow"), 5), (R("Uni-DB-Praktikum4", True), 4),
                         (R("Pluto27-Web", True), 2), (R("Uni-DB-Praktikum3", True), 1)],
                created=[(R("flawlessFlow", False, "Python"), now.strftime("%Y-%m-04T10:00:00Z")),
                         (R("Uni-DB-Praktikum4", True, "Java"), now.strftime("%Y-%m-01T10:00:00Z"))])


def mix(c1, c2, t):
    a = [int(c1[i:i+2], 16) for i in (1, 3, 5)]
    b = [int(c2[i:i+2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(p + (q - p) * t):02x}" for p, q in zip(a, b))


def streaks(days, today):
    """(aktuelle, längste) Serie in Tagen. Heute ohne Beitrag bricht die Serie noch nicht."""
    from datetime import timedelta
    longest = run = 0
    for k in sorted(days):
        run = run + 1 if days[k] > 0 else 0
        longest = max(longest, run)
    cur, d = 0, today if days.get(today.isoformat(), 0) > 0 else today - timedelta(days=1)
    while days.get(d.isoformat(), 0) > 0:
        cur, d = cur + 1, d - timedelta(days=1)
    return cur, longest


def contrib_svg(c):
    from datetime import timedelta
    days, today = c["days"], c["now"].date()
    col = FIL[2 % len(FIL)]                               # Beiträge in Filament 3 (Traffic nutzt Filament 1)
    levels = [mix(T["card"], T["border"], .7)] + [mix(T["card"], col, k) for k in (.3, .55, .8, 1.0)]
    start = today - timedelta(days=today.weekday()) - timedelta(weeks=52)
    span = [start + timedelta(days=i) for i in range((today - start).days + 1)]
    vals = [days.get(d.isoformat(), 0) for d in span]
    nz = sorted(v for v in vals if v)
    th = [nz[min(len(nz) - 1, int(p * len(nz)))] for p in (.25, .5, .75)] if nz else [1, 2, 3]
    lvl = lambda v: 0 if v <= 0 else 1 + sum(v > t for t in th)
    cur, longest = streaks(days, today)

    cell, gap = 14, 3
    step, left, top = cell + gap, 44, 96
    w, h = left + 53 * step + 18, top + 7 * step + 46
    o = [card(w, h, "<style>.k{animation:f .5s ease backwards}@keyframes f{from{opacity:0}}"
                    "@media (prefers-reduced-motion:reduce){.k{animation:none}}</style>")]
    o.append(f'<text x="20" y="32" fill="{T["text"]}" font-size="16" font-weight="600">{x(L["contrib"])}</text>')
    o.append(f'<text x="20" y="50" fill="{T["muted"]}" font-size="11">{x(L["contrib_sub"])}</text>')
    sx = w - 20
    for val, cap in reversed([(sum(vals), L["total"]), (L["days"].format(n=cur), L["streak"]),
                              (L["days"].format(n=longest), L["longest"])]):
        o.append(f'<text x="{sx}" y="34" text-anchor="end" fill="{T["text"]}" font-size="18" font-weight="700">{val}</text>'
                 f'<text x="{sx}" y="50" text-anchor="end" fill="{T["muted"]}" font-size="10">{cap}</text>')
        sx -= 104
    last = None
    for wk in range(53):
        d0 = start + timedelta(weeks=wk)
        if d0.month != last and d0.day <= 7:
            o.append(f'<text x="{left + wk*step}" y="{top-8}" fill="{T["muted"]}" font-size="10">{L["months"][d0.month-1]}</text>')
            last = d0.month
    for row, name in zip((0, 2, 4), L["weekdays"]):
        o.append(f'<text x="{left-8}" y="{top + row*step + 11}" text-anchor="end" fill="{T["muted"]}" font-size="9">{name}</text>')
    for i, (d, v) in enumerate(zip(span, vals)):
        wk, row = divmod(i, 7)
        o.append(f'<rect class="k" style="animation-delay:{wk*18}ms" x="{left + wk*step}" y="{top + row*step}" '
                 f'width="{cell}" height="{cell}" rx="2" fill="{levels[lvl(v)]}">'
                 f'<title>{d.strftime("%d.%m.%Y")}: {v}</title></rect>')
    fy = top + 7 * step + 26
    lx = w - 18 - 5 * step - 44
    o.append(f'<text x="{lx-6}" y="{fy}" text-anchor="end" fill="{T["muted"]}" font-size="10">{L["less"]}</text>')
    for j, cc in enumerate(levels):
        o.append(f'<rect x="{lx + j*step}" y="{fy-10}" width="{cell}" height="{cell}" rx="2" fill="{cc}"/>')
    o.append(f'<text x="{lx + 5*step + 2}" y="{fy}" fill="{T["muted"]}" font-size="10">{L["more"]}</text></svg>')
    return "".join(o)


def activity_svg(c):
    """Aktivität des laufenden Monats wie bei GitHub – öffentliche Repos mit Namen, private anonym."""
    now = c["now"]
    pl = lambda n, en_s="s", de_s="s": "" if n == 1 else (en_s if CFG.get("lang", "en") == "en" else de_s)
    rows = []                                              # (y-Abstand, svg) – Höhe ergibt sich am Ende
    y = 34
    o = []
    o.append(f'<text x="24" y="{y}" fill="{T["muted"]}" font-family="{MONO}" font-size="12">'
             f'{L["months_long"][now.month-1]} {now.year}</text>')
    o.append(f'<rect x="{24 + tw(L["months_long"][now.month-1] + " 0000", 12) + 14}" y="{y-5}" '
             f'width="{W - 48 - tw(L["months_long"][now.month-1] + " 0000", 12) - 14}" height="1" fill="{T["border"]}"/>')
    commits = [cm for cm in c["commits"] if cm[1] > 0]
    if not commits and not c["created"]:
        o.append(f'<text x="24" y="{y+40}" fill="{T["muted"]}" font-size="13">{L["nothing"]}</text>')
        y += 64
    if commits:
        y += 40
        tot = sum(n for _, n in commits)
        o.append(f'<circle cx="34" cy="{y-5}" r="9" fill="none" stroke="{FIL[0]}" stroke-width="2.5"/>'
                 f'<text x="54" y="{y}" fill="{T["text"]}" font-size="15" font-weight="600">'
                 f'{x(L["created_commits"].format(c=tot, s=pl(tot), r=len(commits), ies="ies" if len(commits)!=1 else "y"))}</text>')
        mx = max(n for _, n in commits)
        priv_i = 0
        for i, (repo, n) in enumerate(commits):
            y += 28
            colr = FIL[i % len(FIL)]
            if repo["isPrivate"]:
                priv_i += 1
                label = f'{L["private_repo"]} {priv_i}'
                o.append(f'<text x="54" y="{y}" fill="{T["muted"]}" font-size="13" font-style="italic">{x(label)}</text>')
            else:
                o.append(f'<text x="54" y="{y}" fill="{T["text"]}" font-size="13">{x(OWNER)}/<tspan font-weight="600">{x(repo["name"])}</tspan></text>')
            o.append(f'<text x="560" y="{y}" text-anchor="end" fill="{T["muted"]}" font-size="12">'
                     f'{x(L["commits"].format(n=n, s=pl(n)))}</text>')
            bw = 360 * n / mx
            o.append(f'<rect x="590" y="{y-10}" width="360" height="10" rx="5" fill="{T["bg"]}"/>'
                     f'<rect x="590" y="{y-10}" width="{bw:.1f}" height="10" rx="5" fill="{colr}"/>')
    if c["created"]:
        y += 46
        n = len(c["created"])
        o.append(f'<rect x="25" y="{y-14}" width="18" height="18" rx="4" fill="none" stroke="{FIL[1]}" stroke-width="2.5"/>'
                 f'<text x="54" y="{y}" fill="{T["text"]}" font-size="15" font-weight="600">'
                 f'{x(L["created_repos"].format(n=n, ies="ies" if n != 1 else "y"))}</text>')
        priv = 0
        for repo, at in c["created"]:
            if repo["isPrivate"]:
                priv += 1
                continue
            y += 28
            d = datetime.fromisoformat(at.replace("Z", "+00:00"))
            lang = (repo.get("primaryLanguage") or {}).get("name")
            o.append(f'<text x="54" y="{y}" fill="{T["text"]}" font-size="13">{x(OWNER)}/<tspan font-weight="600">{x(repo["name"])}</tspan></text>')
            if lang:
                o.append(f'<circle cx="596" cy="{y-4}" r="5" fill="{FIL[1]}"/>'
                         f'<text x="608" y="{y}" fill="{T["muted"]}" font-size="12">{x(lang)}</text>')
            o.append(f'<text x="{W-24}" y="{y}" text-anchor="end" fill="{T["muted"]}" font-size="12">{d.strftime("%d.%m.")}</text>')
        if priv:
            y += 28
            o.append(f'<text x="54" y="{y}" fill="{T["muted"]}" font-size="13" font-style="italic">'
                     f'{x(L["more_private"].format(n=priv))}</text>')
    h = y + 28
    return card(W, h) + "".join(o) + "</svg>"


# ================================================================= Footer
def footer_svg():
    H = 56
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" font-family="{MONO}">']
    # Purge-Line: welliger Strich, der die Farben nacheinander "spült"
    seg = (W - 200) / len(FIL)
    for i, c in enumerate(FIL):
        x0 = 100 + i * seg
        d = f"M{x0},20 " + " ".join(f"Q{x0+k*20+10},{14 if k%2 else 26} {x0+(k+1)*20},20" for k in range(int(seg // 20)))
        o.append(f'<path d="{d}" fill="none" stroke="{c}" stroke-width="4" stroke-linecap="round"/>')
    o.append(f'<text x="{W/2}" y="48" text-anchor="middle" fill="{T["muted"]}" font-size="12">{x(L["end"])}</text></svg>')
    return "".join(o)


# ================================================================= README
def img(path, alt, width="100%"):
    return f'<img src="{path}" alt="{x(alt)}" width="{width}">'


def build_readme(parts):
    tpl = (ROOT / "README.template.md").read_text(encoding="utf-8")
    tpl = re.sub(r"<!--.*?-->\s*", "", tpl, count=1, flags=re.S)   # Erklär-Kommentar der Vorlage entfernen
    lines, out = tpl.split("\n"), []
    ph = lambda ln: re.fullmatch(r"\s*\{\{(\w+)\}\}\s*", ln)
    for i, ln in enumerate(lines):
        m = ph(ln)
        if m:
            val = parts.get(m.group(1))
            if not val:
                # leerer Abschnitt: Platzhalter weg – Überschrift nur, wenn darunter kein anderer
                # gefüllter Platzhalter mehr folgt (z. B. Print log = Contributions + Aktivität)
                nxt = next((l for l in lines[i+1:] if l.strip()), "")
                keep = ph(nxt) and parts.get(ph(nxt).group(1))
                if not keep:
                    while out and not out[-1].strip():
                        out.pop()
                    if out and out[-1].lstrip().startswith("#"):
                        out.pop()
                continue
            out.append(val)
        else:
            out.append(ln)
    text = re.sub(r"\n{3,}", "\n\n", "\n".join(out)).strip() + "\n"
    return "<!-- automatisch erzeugt – bitte README.template.md / profile.json bearbeiten -->\n" + text


def main():
    demo = "--demo" in sys.argv
    repos = demo_repos(int(sys.argv[sys.argv.index("--demo") + 1]) if demo and len(sys.argv) > 2 else 0) \
        if demo else fetch_repos()
    sec = CFG.get("sections", {})
    ASSETS.mkdir(exist_ok=True)
    (ASSETS / "repos").mkdir(exist_ok=True)
    for old in (ASSETS / "repos").glob("*.svg"):         # Karten gelöschter/versteckter Repos aufräumen
        old.unlink()

    parts = {}
    (ASSETS / "header.svg").write_text(header_svg(), encoding="utf-8")
    parts["HEADER"] = f'<p align="center">{img("assets/header.svg", CFG["name"])}</p>'

    if sec.get("skills", True) and CFG.get("skills"):
        (ASSETS / "skills.svg").write_text(skills_svg(), encoding="utf-8")
        parts["SKILLS"] = img("assets/skills.svg", "Skills")

    if sec.get("projects", True):
        cards = []
        for i, r in enumerate(pick_projects(repos)):
            f = f"assets/repos/{r['name']}.svg"
            (ROOT / f).write_text(repo_svg(r, FIL[i % len(FIL)]), encoding="utf-8")
            cards.append(f'<a href="{x(r["html_url"])}">{img(f, r["name"], "49%")}</a>')
        # zwei Karten pro Zeile; GitHub bricht 49%-Bilder automatisch um
        parts["PROJECTS"] = '<p align="center">\n' + "\n".join(cards) + "\n</p>" if cards else ""

    if sec.get("contributions", True) or sec.get("activity", True):
        try:
            c = demo_contrib() if demo else fetch_contrib()
            if sec.get("contributions", True):
                (ASSETS / "contributions.svg").write_text(contrib_svg(c), encoding="utf-8")
                parts["CONTRIBUTIONS"] = img("assets/contributions.svg", "Contributions")
            if sec.get("activity", True):
                (ASSETS / "activity.svg").write_text(activity_svg(c), encoding="utf-8")
                parts["ACTIVITY"] = img("assets/activity.svg", "Activity")
        except Exception as e:                            # z. B. Token ohne GraphQL-Rechte -> Abschnitte weglassen
            print(f"Contributions übersprungen: {e}")

    if sec.get("languages", True):
        svg = languages_svg(repos)
        if svg:
            (ASSETS / "languages.svg").write_text(svg, encoding="utf-8")
            parts["LANGUAGES"] = img("assets/languages.svg", "Languages")

    # Traffic-Grafik stammt von traffic_graph.py (Theme "profile"); nur einbinden, wenn vorhanden
    if sec.get("traffic", True) and (ASSETS / "traffic-profile.svg").exists():
        parts["TRAFFIC"] = img("assets/traffic-profile.svg", "Repo traffic")

    links = [f'<a href="{x(l["url"])}">{x(l["label"])}</a>' for l in CFG.get("links", []) if l.get("url")]
    parts["LINKS"] = '<p align="center">' + "  ·  ".join(links) + "</p>" if links else ""

    (ASSETS / "footer.svg").write_text(footer_svg(), encoding="utf-8")
    parts["FOOTER"] = f'<p align="center">{img("assets/footer.svg", "end of print")}</p>'

    (ROOT / "README.md").write_text(build_readme(parts), encoding="utf-8")
    print(f"ok: {len(repos)} Repos, README.md + assets/ geschrieben")


if __name__ == "__main__":
    main()
