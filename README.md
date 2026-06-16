# Garmin Wellness-Konverter

Wandelt Garmin **Wellness-`.fit`-Dateien** (Ganztags-Gesundheitsdaten: Herzfrequenz,
Stress, Atmung, Aktivität, Schlaf) in übersichtliche **CSV-Tabellen** um und baut
daraus ein **HTML-Dashboard**, das man im Browser ansehen kann.

> Diese Dateien sind *keine* Trainings-/GPS-Aufzeichnungen, sondern die
> Hintergrund-Gesundheitsdaten, die die Uhr den ganzen Tag über sammelt.

---

## In 3 Schritten loslegen

1. **`.fit`-Dateien hineinlegen** — alle deine Wellness-`.fit`-Dateien in den Ordner
   [`raw_fit/`](raw_fit/) kopieren (einfach reinziehen, beliebig viele).
2. **Skript starten:**
   ```bash
   python run.py
   ```
3. **Ergebnis ansehen** — die Datei `wellness_report.html` öffnet sich per Doppelklick
   im Browser. Die Tabellen liegen daneben im Ordner `csv_output/`.

Das war's. Beim nächsten Mal einfach neue Dateien in `raw_fit/` legen und erneut
`python run.py` ausführen.

---

## Einmalige Einrichtung

Du brauchst **Python 3.9 oder neuer**. Prüfen mit `python --version`.
Dann die benötigten Pakete installieren (einmalig):

```bash
pip install -r requirements.txt
```

<details>
<summary>Empfohlen: virtuelle Umgebung (sauberer, optional)</summary>

```bash
python -m venv .venv
# Windows:
.venv\Scripts\activate
# macOS / Linux:
source .venv/bin/activate

pip install -r requirements.txt
```
</details>

---

## Woher bekomme ich die `.fit`-Dateien?

Bei Garmin Connect über **Datenexport** (Garmin-Konto → „Ich“ →
„Meine Daten exportieren“). Im Export liegen u. a. Dateien wie
`..._WELLNESS.fit`, `..._SLEEP_DATA.fit`, `..._METRICS.fit`. Genau die kommen
nach `raw_fit/`.

---

## Was kommt heraus?

Im Ordner `csv_output/`:

| Datei                     | Inhalt |
|---------------------------|--------|
| `heart_rate.csv`          | Zeit, Herzfrequenz (bpm). **`0` = keine Messung** (Uhr aus/kein Hautkontakt). |
| `stress.csv`              | Zeit, Stresswert 0–100. `valid=False` = nicht messbar (`-1`/`-2`). |
| `respiration.csv`         | Zeit, Atemfrequenz (Atemzüge/min). |
| `activity_monitoring.csv` | Zeit, Aktivitätstyp, Schritte, Intensität, Kalorien … |
| `daily_summary.csv`       | Datum, Ruheumsatz (kcal/Tag), Ruheherzfrequenz. |
| `raw/<name>.csv`          | Verlustfreie 1:1-Kopie jeder Datei (zum Nachschauen/Debuggen). |

Und im Hauptordner: **`wellness_report.html`** — das Dashboard mit
Kennzahlen-Karten und Diagrammen (Herzfrequenz, Verteilung, Stress, Atmung,
Aktivitäts-Aufteilung).

### Zeiten = lokale Zeit
FIT speichert intern alles in UTC. Das Skript liest den Zeitzonen-Versatz aus den
Dateien selbst und rechnet die Tabellen in **lokale Zeit** um, damit ein Tag sauber
von 00:00 bis 00:00 läuft. Das passt sich automatisch an jede Zeitzone an.

---

## Aufbau des Projekts

```
garmin-wellness-konverter/
├── run.py               # Hauptskript: führt beide Schritte aus  ← das hier starten
├── fit_to_csv.py        # Schritt 1: .fit  -> CSV-Tabellen
├── build_dashboard.py   # Schritt 2: CSV   -> wellness_report.html
├── requirements.txt     # benötigte Pakete
├── raw_fit/             # HIER deine .fit-Dateien ablegen
├── csv_output/          # wird erzeugt (Tabellen)
└── wellness_report.html # wird erzeugt (Dashboard)
```

Jedes Skript ist Schritt für Schritt auf Deutsch kommentiert. Du kannst die
Schritte auch einzeln laufen lassen:

```bash
python fit_to_csv.py      # nur die CSVs erzeugen
python build_dashboard.py # nur das Dashboard (neu) bauen
```

---

## Hilfe bei Problemen

- **„Keine .fit-Dateien gefunden“** → Liegen die Dateien wirklich in `raw_fit/`
  und enden auf `.fit`?
- **`ModuleNotFoundError`** → `pip install -r requirements.txt` ausführen (ggf. in
  der aktivierten virtuellen Umgebung).
- **Dashboard ist leer / zeigt nichts** → Die Diagramme laden die Plotly-Bibliothek
  aus dem Internet. Beim ersten Öffnen sollte eine Internetverbindung bestehen.
- **`python` wird nicht gefunden** → Unter Windows evtl. `py` statt `python`
  verwenden: `py run.py`.

---

## Hinweis zum Datenschutz

`.fit`-Dateien enthalten persönliche Gesundheitsdaten. Die mitgelieferte
`.gitignore` sorgt dafür, dass `raw_fit/*.fit` und die erzeugten Ausgaben **nicht**
versehentlich in ein öffentliches GitHub-Repo hochgeladen werden.
