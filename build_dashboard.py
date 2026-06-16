"""SCHRITT 2: Aus den CSV-Tabellen ein optisches Dashboard bauen.

Was dieses Skript tut, in einem Satz:
    Es liest die Tabellen aus ``csv_output/`` und erzeugt eine einzige HTML-Datei
    ``wellness_report.html``, die man im Browser oeffnen kann.

Das Dashboard kennt die Bedeutung der Daten und erzaehlt eine Wellness-Geschichte:
Herzfrequenz, Stress, Atmung und Aktivitaet ueber den Tag, plus Kennzahlen oben.

Zuerst ``fit_to_csv.py`` ausfuehren, damit die Tabellen existieren.
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd
import plotly.express as px

# Pfade relativ zum Skript-Ordner (egal, von wo gestartet wird).
PROJECT_ROOT = Path(__file__).resolve().parent
CSV_DIR = PROJECT_ROOT / "csv_output"
REPORT_PATH = PROJECT_ROOT / "wellness_report.html"

# Feste Farben pro Metrik (im ganzen Dashboard wiedererkennbar).
HR_COLOR = "#F05A28"      # Herzfrequenz - orange
STRESS_COLOR = "#0F4C81"  # Stress - blau
RESP_COLOR = "#2A9D8F"    # Atmung - tuerkis
# Kategorien-Palette fuer das Aktivitaets-Ringdiagramm.
CAT_PALETTE = ["#0F4C81", "#F05A28", "#2A9D8F", "#B56576", "#3A86FF", "#E9C46A"]

# Wird eine Zeitreihe laenger als so viele Minuten nicht gemessen, gilt das als
# Luecke (Geraet nicht getragen). Wir zeichnen dann KEINE Linie darueber - sonst
# taeuscht eine schraege Gerade Messwerte vor, die es nie gab.
GAP_MINUTES = 15


def style(fig, height: int = 360, top: int = 24, bottom: int = 44):
    """Einheitliches Aussehen anwenden und als HTML-Schnipsel zurueckgeben."""
    fig.update_layout(
        template="plotly_white",
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(247,251,255,0.6)",
        font=dict(family="Segoe UI, Tahoma, sans-serif", size=13, color="#1f2937"),
        colorway=CAT_PALETTE,
        margin=dict(l=48, r=22, t=top, b=bottom),
        height=height,
        hovermode="x unified",
        hoverlabel=dict(bgcolor="white", font_size=12, font_family="Segoe UI, sans-serif"),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0),
    )
    fig.update_xaxes(showgrid=False, showline=True, linecolor="rgba(15,76,129,0.18)",
                     ticks="outside", tickcolor="rgba(15,76,129,0.18)")
    fig.update_yaxes(showgrid=True, gridcolor="rgba(15,76,129,0.08)", zeroline=False)
    return fig.to_html(full_html=False, include_plotlyjs=False, config={"displaylogo": False})


def read(name: str, **kw) -> pd.DataFrame:
    """Eine CSV aus csv_output/ laden; leeren DataFrame, falls nicht vorhanden."""
    p = CSV_DIR / name
    return pd.read_csv(p, **kw) if p.exists() else pd.DataFrame()


def split_gaps(df: pd.DataFrame, ycol: str, tcol: str = "timestamp") -> pd.DataFrame:
    """An jeder zeitlichen Luecke (> GAP_MINUTES) einen Leerwert einfuegen.

    Dadurch unterbricht Plotly die Linie an dieser Stelle, statt eine
    irrefuehrende Gerade ueber den datenlosen Zeitraum zu ziehen.
    """
    df = df[[tcol, ycol]].sort_values(tcol).copy()
    is_gap = df[tcol].diff() > pd.Timedelta(minutes=GAP_MINUTES)
    breaks = df[is_gap].copy()
    breaks[ycol] = None
    breaks[tcol] = breaks[tcol] - pd.Timedelta(seconds=1)
    return pd.concat([df, breaks]).sort_values(tcol)


def panel(title: str, sub: str, body: str) -> str:
    """Eine Diagramm-Kachel (Ueberschrift + Untertitel + Inhalt) als HTML."""
    return f"""
    <section class="panel">
      <div class="panel-header"><h2>{title}</h2><div class="sub">{sub}</div></div>
      {body}
    </section>"""


# --------------------------------------------------------------------------- #
# Einzelne Diagramme
# --------------------------------------------------------------------------- #
def heart_rate_chart(hr: pd.DataFrame) -> str:
    """Herzfrequenz-Verlauf ueber die Zeit (0 = keine Messung, wird entfernt)."""
    hr = hr[hr["heart_rate_bpm"] > 0]
    data = split_gaps(hr, "heart_rate_bpm")  # Linie an Mess-Luecken unterbrechen
    fig = px.area(data, x="timestamp", y="heart_rate_bpm")
    fig.update_traces(line=dict(color=HR_COLOR, width=1.6),
                      fillcolor="rgba(240,90,40,0.10)", connectgaps=False,
                      hovertemplate="%{y:.0f} bpm<extra></extra>")
    fig.update_yaxes(title="bpm")
    fig.update_xaxes(title="")
    return style(fig, 340)


def stress_chart(st: pd.DataFrame) -> str:
    """Stress-Verlauf 0-100 mit farbig hinterlegten Ruhe-/Hoch-Baendern."""
    st = st[st["valid"] == True]  # noqa: E712
    data = split_gaps(st, "stress_level")
    fig = px.line(data, x="timestamp", y="stress_level")
    fig.update_traces(line=dict(color=STRESS_COLOR, width=1.4), connectgaps=False,
                      hovertemplate="Stress %{y:.0f}<extra></extra>")
    # Garmin-Stressbaender: 0-25 Ruhe (gruen), 76-100 hoch (orange).
    for y0, y1, c in [(0, 25, "rgba(42,157,143,0.12)"), (76, 100, "rgba(240,90,40,0.12)")]:
        fig.add_hrect(y0=y0, y1=y1, line_width=0, fillcolor=c, layer="below")
    fig.update_yaxes(title="Stress (0-100)", range=[0, 100])
    fig.update_xaxes(title="")
    return style(fig, 320)


def respiration_chart(rs: pd.DataFrame) -> str:
    """Atemfrequenz-Verlauf (Atemzuege pro Minute), nur gueltige Werte."""
    rs = rs[(rs["valid"] == True) & (rs["respiration_brpm"] > 0)]  # noqa: E712
    data = split_gaps(rs, "respiration_brpm")
    fig = px.line(data, x="timestamp", y="respiration_brpm")
    fig.update_traces(line=dict(color=RESP_COLOR, width=1.4), connectgaps=False,
                      hovertemplate="%{y:.1f} /min<extra></extra>")
    fig.update_yaxes(title="Atemzüge / min")
    fig.update_xaxes(title="")
    return style(fig, 300)


def hr_distribution_chart(hr: pd.DataFrame) -> str:
    """Histogramm: wie viele Minuten (ca.) auf welcher Herzfrequenz verbracht wurden."""
    hr = hr[hr["heart_rate_bpm"] > 0]
    fig = px.histogram(hr, x="heart_rate_bpm", nbins=34)
    fig.update_traces(marker=dict(color=HR_COLOR, line=dict(color="white", width=1)),
                      hovertemplate="%{x} bpm: %{y} Min.<extra></extra>")
    fig.update_xaxes(title="bpm")
    fig.update_yaxes(title="Minuten (ca.)")
    fig.update_layout(bargap=0.04)
    return style(fig, 300)


# Verstaendliche deutsche Namen fuer Garmins Aktivitaets-Zustaende.
ACTIVITY_LABELS = {
    "sedentary": "Ruhend / sitzend", "walking": "Gehen", "running": "Laufen",
    "generic": "Allgemein aktiv", "sleep": "Schlaf",
}


def activity_breakdown_chart(act: pd.DataFrame) -> str:
    """Ring-Diagramm: Anteil der Monitoring-Datensaetze je Aktivitaetszustand."""
    counts = act["activity_type"].fillna("(unbekannt)").value_counts().reset_index()
    counts.columns = ["activity_type", "n"]
    counts["label"] = counts["activity_type"].map(lambda a: ACTIVITY_LABELS.get(a, a))
    fig = px.pie(counts, names="label", values="n", hole=0.58)
    fig.update_traces(
        sort=False, direction="clockwise",
        textposition="inside", texttemplate="%{percent:.0%}", insidetextfont=dict(color="white"),
        marker=dict(line=dict(color="white", width=2)),
        hovertemplate="%{label}: %{value} Datensätze (%{percent})<extra></extra>",
    )
    fig.update_layout(
        showlegend=True,
        annotations=[dict(text="Aktivität", x=0.5, y=0.5, font_size=14, showarrow=False, font_color="#526173")],
        legend=dict(orientation="h", yanchor="top", y=-0.02, xanchor="center", x=0.5),
    )
    return style(fig, 340, bottom=20)


def stat_card(value, label, hint="") -> str:
    """Eine Kennzahl-Karte (grosse Zahl + Beschriftung) als HTML."""
    h = f'<div class="hint">{hint}</div>' if hint else ""
    return f'<div class="card"><div class="k">{value}</div><div class="label">{label}</div>{h}</div>'


def build_dashboard() -> Path:
    """Das komplette HTML-Dashboard erzeugen und speichern."""
    # Die fuenf Tabellen einlesen.
    hr = read("heart_rate.csv", parse_dates=["timestamp"])
    st = read("stress.csv", parse_dates=["timestamp"])
    rs = read("respiration.csv", parse_dates=["timestamp"])
    act = read("activity_monitoring.csv")
    summ = read("daily_summary.csv")

    # ---- Kennzahlen fuer die Karten oben ----
    hr_valid = hr[hr["heart_rate_bpm"] > 0] if not hr.empty else hr
    st_valid = st[st["valid"] == True] if not st.empty else st  # noqa: E712
    rs_valid = rs[(rs["valid"] == True) & (rs["respiration_brpm"] > 0)] if not rs.empty else rs  # noqa: E712

    # Zeitspanne der Messung (fuer den Kopfbereich).
    span = ""
    if not hr.empty:
        span = f"{hr['timestamp'].min():%Y-%m-%d %H:%M} &rarr; {hr['timestamp'].max():%Y-%m-%d %H:%M}"

    cards = "".join([
        stat_card(f"{hr_valid['heart_rate_bpm'].min():.0f}-{hr_valid['heart_rate_bpm'].max():.0f}",
                  "Herzfrequenz (bpm)", f"Mittel {hr_valid['heart_rate_bpm'].mean():.0f}") if not hr_valid.empty else "",
        stat_card(f"{st_valid['stress_level'].mean():.0f}",
                  "Mittl. Stress (0-100)", f"{len(st_valid)} Messungen") if not st_valid.empty else "",
        stat_card(f"{rs_valid['respiration_brpm'].mean():.1f}",
                  "Mittl. Atmung", "Atemzüge / min") if not rs_valid.empty else "",
        stat_card(f"{int(summ['resting_heart_rate_bpm'].dropna().iloc[0])}",
                  "Ruheherzfrequenz", "bpm") if not summ.empty and "resting_heart_rate_bpm" in summ and summ['resting_heart_rate_bpm'].notna().any() else "",
        stat_card(f"{int(summ['resting_metabolic_rate_kcal_day'].dropna().iloc[0])}",
                  "Ruheumsatz", "kcal / Tag") if not summ.empty and summ['resting_metabolic_rate_kcal_day'].notna().any() else "",
    ])

    # ---- Diagramm-Kacheln (nur wenn Daten vorhanden) ----
    panels = []
    if not hr.empty:
        panels.append(panel("Herzfrequenz im Zeitverlauf",
                            "Messwerte pro Minute (lokale Zeit). 0-bpm 'keine Messung' entfernt; Linie bricht an Mess-Lücken.",
                            heart_rate_chart(hr)))
        panels.append(panel("Herzfrequenz-Verteilung",
                            "Wie viele Minuten auf welchem Herzfrequenz-Niveau verbracht wurden.",
                            hr_distribution_chart(hr)))
    if not st.empty:
        panels.append(panel("Stress im Zeitverlauf",
                            "Garmin-Stresswert 0-100 (grünes Band = Ruhe ≤25, orange = hoch ≥76). -1/-2 'nicht messbar' entfernt.",
                            stress_chart(st)))
    if not rs.empty:
        panels.append(panel("Atmung im Zeitverlauf",
                            "Atemfrequenz (offiziell vom Garmin SDK dekodiert), in Atemzügen pro Minute.",
                            respiration_chart(rs)))
    if not act.empty:
        panels.append(panel("Aktivität über den Tag",
                            "Anteil der Monitoring-Datensätze je erkanntem Aktivitätszustand (grobe Tagesaufteilung).",
                            activity_breakdown_chart(act)))

    html = f"""<!DOCTYPE html>
<html lang="de">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Wellness-Dashboard</title>
  <script src="https://cdn.plot.ly/plotly-2.35.2.min.js"></script>
  <style>
    * {{ box-sizing: border-box; }}
    body {{ margin:0; font-family:"Segoe UI",Tahoma,sans-serif; color:#1f2937;
      background: radial-gradient(1200px 500px at 90% -10%, rgba(240,90,40,0.16), transparent 60%),
                  radial-gradient(900px 600px at 0% 20%, rgba(15,76,129,0.18), transparent 55%),
                  linear-gradient(160deg,#f7fbff,#ffe9df); min-height:100vh; }}
    .wrap {{ max-width:1180px; margin:0 auto; padding:28px 18px 48px; }}
    .hero {{ background:linear-gradient(120deg, rgba(15,76,129,0.95), rgba(240,90,40,0.92));
      color:#fff; border-radius:20px; padding:24px; box-shadow:0 10px 35px rgba(23,35,52,0.2); margin-bottom:18px; }}
    .hero h1 {{ margin:0 0 8px; font-size:clamp(24px,4vw,38px); }}
    .hero p {{ margin:0; opacity:0.95; max-width:880px; }}
    .summary {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(150px,1fr)); gap:12px; margin-top:18px; }}
    .card {{ background:rgba(255,255,255,0.16); border:1px solid rgba(255,255,255,0.45); border-radius:14px;
      padding:14px 14px 12px; transition:transform .15s ease, background .15s ease; }}
    .card:hover {{ transform:translateY(-2px); background:rgba(255,255,255,0.24); }}
    .k {{ font-size:27px; font-weight:700; line-height:1; letter-spacing:-0.5px; }}
    .label {{ font-size:13px; opacity:0.92; margin-top:7px; }}
    .hint {{ font-size:11px; opacity:0.8; margin-top:3px; }}
    .panel {{ backdrop-filter:blur(8px); background:rgba(255,255,255,0.82); border:1px solid rgba(15,76,129,0.14);
      border-radius:18px; padding:18px 18px 8px; margin-top:16px; box-shadow:0 12px 30px rgba(15,23,42,0.09); }}
    .panel-header {{ display:flex; justify-content:space-between; align-items:baseline; gap:12px; flex-wrap:wrap; margin-bottom:4px; }}
    .panel-header h2 {{ margin:0; font-size:19px; letter-spacing:-0.3px; }}
    .sub {{ color:#526173; font-size:12.5px; max-width:560px; text-align:right; }}
    .footer {{ color:#334155; margin-top:20px; font-size:12.5px; text-align:center; opacity:0.85; }}
    @media (max-width:760px) {{ .sub {{ text-align:left; }} }}
  </style>
</head>
<body>
  <div class="wrap">
    <header class="hero">
      <h1>Wellness-Dashboard</h1>
      <p>Herzfrequenz, Stress, Atmung und Aktivität aus deinen Garmin-FIT-Dateien. Zeitspanne: {span or 'k. A.'}.</p>
      <div class="summary">{cards}</div>
    </header>
    {''.join(panels) or '<div class="panel">Keine auswertbaren Daten gefunden. Liegen .fit-Dateien in raw_fit/?</div>'}
    <div class="footer">Erzeugt aus den Tabellen in csv_output/. Erklaerung der Werte siehe README.md.</div>
  </div>
</body>
</html>"""

    REPORT_PATH.write_text(html, encoding="utf-8")
    return REPORT_PATH


def main() -> int:
    if not CSV_DIR.exists():
        print(f"Ordner '{CSV_DIR.name}/' fehlt. Bitte zuerst fit_to_csv.py ausfuehren.")
        return 1
    out = build_dashboard()
    print(f"Dashboard erstellt: {out}")
    print("Zum Ansehen die Datei im Browser oeffnen (Doppelklick).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
