"""SCHRITT 1: Garmin Wellness .fit-Dateien -> auswertbare .csv-Dateien.

Was dieses Skript tut, in einem Satz:
    Es liest alle .fit-Dateien aus dem Ordner ``raw_fit/`` und schreibt daraus
    saubere CSV-Tabellen in den Ordner ``csv_output/``.

Es verwendet das OFFIZIELLE Garmin FIT SDK (Paket ``garmin-fit-sdk``).
Das SDK benennt u. a. die Atemfrequenz (``respiration_rate``) und die
Ruheherzfrequenz (``monitoring_hr_data``) offiziell - die muss man also nicht
mehr selbst entschluesseln.

Es entstehen zwei Arten von Ausgabe in ``csv_output/``:

1. ``raw/<name>.csv`` - eine vollstaendige, verlustfreie Kopie jeder Nachricht
   aus der .fit-Datei (eine Zeile pro Nachricht). Zeiten hier sind UTC.

2. Fuenf aufgeraeumte Tabellen (eine Zeile pro Messwert, alle Dateien gemischt):
       heart_rate.csv          Zeit, Herzfrequenz (bpm)
       stress.csv              Zeit, Stresswert (0-100) + Gueltig-Flag
       respiration.csv         Zeit, Atemfrequenz (Atemzuege/min) + Gueltig-Flag
       activity_monitoring.csv Zeit, Aktivitaetstyp, Schritte, Intensitaet, ...
       daily_summary.csv       Datum, Ruheumsatz, Ruheherzfrequenz
   Zeiten hier sind in LOKALER Zeit (siehe Punkt "Zeitzone" weiter unten).

----------------------------------------------------------------------------
Zwei Knackpunkte, die hier geloest werden (gut zu wissen, aber nicht noetig):

* Zeitstempel-Rekonstruktion: Herzfrequenz-Werte tragen nur ``timestamp_16``
  (eine umlaufende 16-Bit-Uhr), nicht die volle Zeit. Wir bauen die absolute
  Zeit aus dem zuletzt gesehenen vollen Zeitstempel wieder auf - und nehmen als
  Referenz AUSSCHLIESSLICH ``monitoring``-Nachrichten (siehe Kommentar im Code).

* Zeitzone: FIT speichert alles in UTC. Aus ``monitoring_info`` lesen wir den
  Versatz zur lokalen Zeit und rechnen die Tabellen um. Dadurch laeuft ein Tag
  sauber von 00:00 bis 00:00 statt von 22:00 -> 22:00. Das funktioniert
  automatisch fuer JEDE Zeitzone, weil der Versatz aus der Datei selbst kommt.
----------------------------------------------------------------------------
"""
from __future__ import annotations

import csv
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from garmin_fit_sdk import Decoder, Stream

# FIT-Zeitstempel sind Sekunden seit dieser Epoche (UTC).
FIT_EPOCH = datetime(1989, 12, 31, tzinfo=timezone.utc)

# Pfade: alles relativ zum Ordner, in dem dieses Skript liegt - egal, aus
# welchem Verzeichnis man es startet.
PROJECT_ROOT = Path(__file__).resolve().parent
RAW_FIT_DIR = PROJECT_ROOT / "raw_fit"        # HIER kommen die .fit-Dateien rein
OUTPUT_DIR = PROJECT_ROOT / "csv_output"       # HIER landen die CSVs


def to_fit_seconds(dt: datetime) -> int:
    """datetime (UTC) -> FIT-Sekunden (seit 1989-12-31)."""
    return int((dt - FIT_EPOCH).total_seconds())


def from_fit_seconds(secs: int) -> datetime:
    """FIT-Sekunden -> datetime (UTC, zeitzonenbewusst)."""
    return FIT_EPOCH + timedelta(seconds=int(secs))


def to_local(dt_utc: datetime, offset_s: int) -> datetime:
    """UTC-Zeit in lokale Zeit umrechnen, ohne Zeitzonen-Anhang.

    So steht in der CSV z. B. "2026-06-10 00:00:00" statt "...+00:00".
    """
    return (dt_utc + timedelta(seconds=offset_s)).replace(tzinfo=None)


def normalize_value(value: Any) -> str:
    """Beliebigen FIT-Feldwert in einen CSV-tauglichen Text umwandeln."""
    if value is None:
        return ""
    if isinstance(value, (list, dict, tuple)):
        # Listen/Dictionaries als JSON ablegen, damit nichts verloren geht.
        return json.dumps(value, default=str, ensure_ascii=True)
    return str(value)


def local_offset_seconds(messages: dict) -> int | None:
    """Versatz UTC -> lokale Zeit aus ``monitoring_info`` bestimmen (in Sekunden).

    ``local_timestamp`` sind FIT-Sekunden in lokaler Zone, ``timestamp`` ist UTC.
    Die Differenz ist der Zeitzonen-Versatz (z. B. +7200 s = +2 h fuer MESZ).
    Gibt None zurueck, wenn die Datei kein ``monitoring_info`` enthaelt.
    """
    for m in messages.get("monitoring_info_mesgs", []):
        ts = m.get("timestamp")
        local_fit = m.get("local_timestamp")
        if isinstance(ts, datetime) and local_fit is not None:
            return int(local_fit) - to_fit_seconds(ts)
    return None


# --------------------------------------------------------------------------- #
# Verlustfreier Roh-Dump (eine CSV pro .fit-Datei, Zeiten in UTC)
# --------------------------------------------------------------------------- #
def write_raw_dump(messages: dict, out_path: Path) -> tuple[int, int]:
    """Jede dekodierte Nachricht 1:1 als breite Tabelle speichern."""
    rows: list[dict[str, str]] = []
    all_columns: set[str] = {"message_type"}

    # ``messages`` ist {Nachrichtengruppe: [Nachrichten-Dicts]}.
    for group, msgs in messages.items():
        for m in msgs:
            row: dict[str, str] = {"message_type": str(group)}
            for key, value in m.items():
                col = str(key)  # unbekannte Felder haben Zahlen als Schluessel
                row[col] = normalize_value(value)
                all_columns.add(col)
            rows.append(row)

    columns = ["message_type"] + sorted(c for c in all_columns if c != "message_type")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    return len(rows), len(columns)


# --------------------------------------------------------------------------- #
# Aufgeraeumte Metrik-Extraktion (Zeiten in lokaler Zeit)
# --------------------------------------------------------------------------- #
def extract_metrics(messages: dict, source: str, tables: dict[str, list[dict]], offset_s: int) -> None:
    """Die aussagekraeftigen Wellness-Signale aus einer Datei in ``tables`` ziehen."""

    # ---- Herzfrequenz + Aktivitaet aus den monitoring-Nachrichten ----
    last_full = None  # zuletzt gesehener absoluter Zeitstempel, in FIT-Sekunden (UTC)
    for m in messages.get("monitoring_mesgs", []):
        ts = m.get("timestamp")
        abs_utc = None
        if isinstance(ts, datetime):
            # Voller Zeitstempel -> setzt die umlaufende Referenz-Uhr NEU.
            # WICHTIG: Die Uhr wird AUSSCHLIESSLICH aus monitoring-Nachrichten
            # gestellt. Andere Typen (v. a. 'event') tragen ebenfalls einen
            # Zeitstempel, koennen im Datei-Strom aber leicht VOR den monitoring-
            # Saetzen stehen. Wuerde man die Uhr daraus stellen, sieht das naechste
            # timestamp_16 ruecklaeufig aus und die 16-Bit-Umrechnung springt um
            # ~18 h in die Zukunft (ein haeufiger, schwer zu findender Fehler).
            last_full = to_fit_seconds(ts)
            abs_utc = ts
        elif m.get("timestamp_16") is not None and last_full is not None:
            # Absolute Zeit aus der umlaufenden 16-Bit-Uhr rekonstruieren.
            delta = (int(m["timestamp_16"]) - (last_full & 0xFFFF)) & 0xFFFF
            last_full += delta
            abs_utc = from_fit_seconds(last_full)

        if abs_utc is None:
            continue
        abs_ts = to_local(abs_utc, offset_s)

        if m.get("heart_rate") is not None:
            tables["heart_rate"].append(
                {"timestamp": abs_ts, "heart_rate_bpm": m["heart_rate"], "file": source}
            )

        # Aktivitaets-/Schritt-Zeilen (Datensaetze, die Bewegung beschreiben).
        if any(m.get(k) is not None for k in
               ("activity_type", "steps", "distance", "active_calories", "intensity")):
            act = m.get("activity_type")
            tables["activity"].append({
                "timestamp": abs_ts,
                "activity_type": act if isinstance(act, str) else normalize_value(act),
                "intensity": m.get("intensity"),
                "steps": m.get("steps"),
                "distance_m": m.get("distance"),
                "active_calories": m.get("active_calories"),
                "active_time_s": m.get("active_time"),
                "moderate_activity_minutes": m.get("moderate_activity_minutes"),
                "vigorous_activity_minutes": m.get("vigorous_activity_minutes"),
                "file": source,
            })

    # ---- Stress ----
    for m in messages.get("stress_level_mesgs", []):
        stime = m.get("stress_level_time")
        sval = m.get("stress_level_value")
        if isinstance(stime, datetime) and sval is not None:
            tables["stress"].append({
                "timestamp": to_local(stime, offset_s),
                "stress_level": sval,
                "valid": sval >= 0,  # -1 = zu wenig Daten, -2 = zu viel Bewegung
                "file": source,
            })

    # ---- Atmung (offiziell dekodiert: respiration_rate in Atemzuegen/min) ----
    for m in messages.get("respiration_rate_mesgs", []):
        ts = m.get("timestamp")
        rr = m.get("respiration_rate")
        if isinstance(ts, datetime) and rr is not None:
            tables["respiration"].append({
                "timestamp": to_local(ts, offset_s),
                "respiration_brpm": rr,
                "valid": rr >= 0,  # negative Werte = keine Messung
                "file": source,
            })

    # ---- Tageszusammenfassung (+ Ruheherzfrequenz aus monitoring_hr_data) ----
    resting_hr = None
    for m in messages.get("monitoring_hr_data_mesgs", []):
        if m.get("resting_heart_rate") is not None:
            resting_hr = m["resting_heart_rate"]

    for m in messages.get("monitoring_info_mesgs", []):
        lt = m.get("local_timestamp")  # FIT-Sekunden, bereits in lokaler Zone
        local_dt = (FIT_EPOCH + timedelta(seconds=int(lt))).replace(tzinfo=None) if lt is not None else ""
        tables["daily_summary"].append({
            "date": local_dt.date() if isinstance(local_dt, datetime) else "",
            "local_timestamp": local_dt,
            "resting_metabolic_rate_kcal_day": m.get("resting_metabolic_rate"),
            "resting_heart_rate_bpm": resting_hr,
            "file": source,
        })


def write_table(rows: list[dict], out_path: Path, columns: list[str]) -> int:
    """Eine aufgeraeumte Tabelle als CSV schreiben, sortiert nach der ersten Spalte."""
    rows = [r for r in rows if r]
    rows.sort(key=lambda r: (str(r.get(columns[0]) or "")))
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    return len(rows)


def main() -> int:
    # 1) Pruefen, ob der Eingabe-Ordner existiert und .fit-Dateien enthaelt.
    if not RAW_FIT_DIR.exists():
        RAW_FIT_DIR.mkdir(parents=True, exist_ok=True)
        print(f"Ordner '{RAW_FIT_DIR.name}/' wurde erstellt. Bitte .fit-Dateien hineinlegen.")
        return 1

    fit_files = sorted(RAW_FIT_DIR.glob("*.fit"))
    if not fit_files:
        print(f"Keine .fit-Dateien in '{RAW_FIT_DIR.name}/' gefunden.")
        print("Bitte die .fit-Dateien dort hineinlegen und erneut starten.")
        return 1

    print(f"Gefunden: {len(fit_files)} .fit-Datei(en) in '{RAW_FIT_DIR.name}/'.")
    raw_dir = OUTPUT_DIR / "raw"
    raw_dir.mkdir(parents=True, exist_ok=True)

    # 2) Alle Dateien dekodieren und je Datei den Zeitzonen-Versatz bestimmen.
    #    Der erste gefundene Versatz dient als Rueckfall fuer Dateien ohne
    #    monitoring_info (z. B. reine METRICS/SLEEP-Dateien).
    parsed: list[tuple[Path, dict, int | None]] = []
    default_offset: int | None = None
    for fit_path in fit_files:
        messages, errors = Decoder(Stream.from_file(str(fit_path))).read()
        if errors:
            print(f"  WARNUNG bei {fit_path.name}: {errors[0]}")
        offset = local_offset_seconds(messages)
        if offset is not None and default_offset is None:
            default_offset = offset
        parsed.append((fit_path, messages, offset))
    if default_offset is None:
        default_offset = 0  # kein monitoring_info -> bei UTC bleiben
    print(f"Zeitzonen-Versatz: {default_offset / 3600:+.0f} h (UTC -> lokale Zeit)")

    # 3) Sammelbehaelter fuer die fuenf aufgeraeumten Tabellen.
    tables: dict[str, list[dict]] = {
        "heart_rate": [], "stress": [], "respiration": [],
        "activity": [], "daily_summary": [],
    }

    # 4) Jede Datei: Roh-Dump schreiben + Metriken einsammeln.
    converted = 0
    for fit_path, messages, offset in parsed:
        try:
            r, c = write_raw_dump(messages, raw_dir / (fit_path.stem + ".csv"))
            extract_metrics(messages, fit_path.name, tables,
                            offset if offset is not None else default_offset)
            converted += 1
            print(f"  OK: {fit_path.name} -> raw/{fit_path.stem}.csv ({r} Zeilen)")
        except Exception as exc:  # noqa: BLE001
            print(f"  FEHLER bei {fit_path.name}: {exc}")

    # 5) Die fuenf Tabellen schreiben.
    written = {
        "heart_rate.csv": write_table(
            tables["heart_rate"], OUTPUT_DIR / "heart_rate.csv",
            ["timestamp", "heart_rate_bpm", "file"]),
        "stress.csv": write_table(
            tables["stress"], OUTPUT_DIR / "stress.csv",
            ["timestamp", "stress_level", "valid", "file"]),
        "respiration.csv": write_table(
            tables["respiration"], OUTPUT_DIR / "respiration.csv",
            ["timestamp", "respiration_brpm", "valid", "file"]),
        "activity_monitoring.csv": write_table(
            tables["activity"], OUTPUT_DIR / "activity_monitoring.csv",
            ["timestamp", "activity_type", "intensity", "steps", "distance_m",
             "active_calories", "active_time_s", "moderate_activity_minutes",
             "vigorous_activity_minutes", "file"]),
        "daily_summary.csv": write_table(
            tables["daily_summary"], OUTPUT_DIR / "daily_summary.csv",
            ["date", "local_timestamp", "resting_metabolic_rate_kcal_day",
             "resting_heart_rate_bpm", "file"]),
    }

    print(f"\n{converted}/{len(fit_files)} Datei(en) umgewandelt. Tabellen in '{OUTPUT_DIR.name}/':")
    for fname, n in written.items():
        print(f"  {fname}: {n} Zeilen")
    return 0 if converted else 2


if __name__ == "__main__":
    raise SystemExit(main())
