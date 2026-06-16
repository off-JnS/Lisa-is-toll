"""HAUPTSKRIPT - alles in einem Schritt.

So benutzt du dieses Werkzeug:

    1. Lege deine Garmin .fit-Dateien in den Ordner  raw_fit/
    2. Fuehre dieses Skript aus:        python run.py
    3. Oeffne danach im Browser:        wellness_report.html

Dieses Skript ruft nacheinander die beiden Teilschritte auf:
    * fit_to_csv.py    -> wandelt die .fit-Dateien in CSV-Tabellen um (Ordner csv_output/)
    * build_dashboard.py -> baut daraus das Dashboard wellness_report.html

Falls du nur einen einzelnen Schritt willst, kannst du auch direkt
"python fit_to_csv.py" oder "python build_dashboard.py" ausfuehren.
"""
from __future__ import annotations

import sys

import fit_to_csv
import build_dashboard


def main() -> int:
    print("=" * 60)
    print("SCHRITT 1 von 2:  .fit-Dateien  ->  CSV-Tabellen")
    print("=" * 60)
    code = fit_to_csv.main()
    if code != 0:
        # Schritt 1 hat nichts umgewandelt (z. B. keine .fit-Dateien gefunden).
        # Dann macht Schritt 2 keinen Sinn - wir hoeren hier auf.
        print("\nAbgebrochen: Schritt 1 war nicht erfolgreich (siehe Meldung oben).")
        return code

    print("\n" + "=" * 60)
    print("SCHRITT 2 von 2:  CSV-Tabellen  ->  Dashboard (HTML)")
    print("=" * 60)
    code = build_dashboard.main()
    if code != 0:
        return code

    print("\n" + "=" * 60)
    print("FERTIG! Oeffne 'wellness_report.html' im Browser, um die Auswertung zu sehen.")
    print("=" * 60)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
