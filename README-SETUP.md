# Profil-Skin „flawlessFlow“ – Einrichtung

Thema: dein Profil als 3D-Druck. Name wird Schicht für Schicht gedruckt, Skills sind AMS-Spulen,
Repos liegen „auf dem Druckbett“, Sprachen sind der Materialmix, Traffic ist die Flow-Rate.
Alles wird von einer GitHub Action gebaut – du änderst nur Konfiguration und Text.

## Dateien

| Datei                              | Wofür                                                       | Von Hand ändern? |
|------------------------------------|-------------------------------------------------------------|------------------|
| `profile.json`                     | Name, Tagline, Farben, Skills, Repo-Auswahl, Links, Sprache | **ja**           |
| `README.template.md`               | Text + Reihenfolge der Abschnitte                           | **ja**           |
| `scripts/build_profile.py`         | baut Grafiken + README.md                                   | nein             |
| `scripts/traffic_graph.py`         | sammelt Traffic, baut das Traffic-Grid                      | nein             |
| `.github/workflows/profile.yml`    | führt beides aus                                            | nein             |
| `README.md`, `assets/`, `data/`    | werden erzeugt                                              | **nein**         |

## Einrichtung (einmalig)

1. Repo **`flawlessFlow/flawlessFlow`** anlegen (öffentlich), falls noch nicht vorhanden.
   Hast du dort schon eine README.md, kopiere deinen Text vorher in `README.template.md`.
2. Alle Dateien aus dem ZIP ins Repo legen und pushen.
3. Settings → Actions → General → *Workflow permissions* → **Read and write permissions**.
4. Optional für den Traffic-Abschnitt: Fine-grained Token mit
   **Repository permissions → Administration: Read-only** (alle Repos) anlegen und als
   Secret `TRAFFIC_TOKEN` speichern (Settings → Secrets and variables → Actions).
   Ohne Token fällt der Abschnitt einfach weg.
5. Actions → „Profil-Skin“ → **Run workflow**. Fertig.

## Wann wird neu gebaut?

- **sofort**, wenn du `profile.json`, `README.template.md` oder die Skripte änderst und pushst
- **täglich** automatisch – neue Repos, Beschreibungen, Topics, Sterne und Traffic kommen dann von selbst
- **jederzeit** manuell über *Run workflow*

## Typische Anpassungen

- **Neues Repo zeigen:** nichts tun – erscheint automatisch (max. `projects.max` Karten).
  Beschreibung und Topics im Repo selbst pflegen, die Karte übernimmt sie.
- **Repo nach vorne holen:** Name in `projects.pin` eintragen (Reihenfolge = Anzeige).
- **Repo ausblenden:** Name in `projects.hide`.
- **Sortierung:** `"sort": "pushed"` (zuletzt bearbeitet) oder `"stars"`.
- **Skills:** in `skills` Gruppen/Einträge ändern – jede Gruppe wird ein Slot, ab 5 gibt es eine zweite Reihe.
- **Farben:** `theme.filaments` = die 4 „AMS-Farben“, ziehen sich durch alle Grafiken inkl. Traffic.
- **Sprache der Grafiken:** `"lang": "en"` oder `"de"` (Text in der Vorlage schreibst du selbst).
- **Abschnitt abschalten:** in `sections` auf `false` – Überschrift verschwindet mit.
- **Links:** in `links` URL eintragen; leere URLs werden nicht angezeigt.

Lokale Vorschau ohne Token/Internet: `python3 scripts/build_profile.py --demo 5`
(baut mit makeit-wall + 5 Fake-Repos; danach nicht committen, sondern die Action laufen lassen).

## Gut zu wissen

- Traffic speichert GitHub nur 14 Tage; die Historie wächst ab dem ersten Lauf in `data/traffic.json`.
- Animationen (Druck, Spulen, Einblenden) laufen im Browser; wo SVG-Animation nicht geht,
  sieht man einfach den fertigen Zustand.
