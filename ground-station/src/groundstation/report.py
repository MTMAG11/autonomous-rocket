"""Turn a flight log CSV (SD card or ground-station export) into a one-page HTML report.

    python -m groundstation.report [LOG.CSV ...]      (no argument: file picker)

Standard library only (Qt is used just for the file picker).
"""
from __future__ import annotations

import csv
import html
import math
import statistics
import sys
import webbrowser
from pathlib import Path

GAP_MS = 30
BOOST_G = 2.0  # acceleration magnitude treated as motor thrust ...
BOOST_MS = 100  # ... if held this long


def load(path: Path) -> tuple[dict[str, list], int]:
    """Columns as lists (None where blank) and the number of unreadable rows."""
    cols = {k: [] for k in ("t", "ax", "ay", "az", "gx", "gy", "gz", "p", "temp", "alt")}
    names = {"ax": "accel_x_g", "ay": "accel_y_g", "az": "accel_z_g", "gx": "gyro_x_dps",
             "gy": "gyro_y_dps", "gz": "gyro_z_dps", "p": "pressure_hpa", "temp": "bmp_temp_c",
             "alt": "altitude_m"}
    bad = 0
    with open(path, newline="", errors="replace") as f:
        reader = csv.DictReader(f)
        header = reader.fieldnames or []
        tcol = "time_ms" if "time_ms" in header else "rocket_t_ms"
        if tcol not in header or "altitude_m" not in header:
            raise ValueError("not a flight log (missing time or altitude columns)")
        for row in reader:
            try:
                if None in row.values():  # cut off mid-line (power pulled)
                    raise ValueError
                t = float(row[tcol])
                vals = {k: (float(row[n]) if row.get(n) else None) for k, n in names.items()}
                if not all(v is None or math.isfinite(v) for v in (t, *vals.values())):
                    raise ValueError
            except (ValueError, TypeError, KeyError):
                bad += 1
                continue
            cols["t"].append(t)
            for k, v in vals.items():
                cols[k].append(v)
    if len(cols["t"]) < 2:
        raise ValueError("the log has no usable data rows")
    return cols, bad


def summarize(c: dict[str, list], bad: int) -> dict:
    t = c["t"]
    t0 = t[0]
    sec = [(x - t0) / 1000.0 for x in t]
    steps = [b - a for a, b in zip(t, t[1:])]
    duration = sec[-1]
    # altitude relative to the median of the first 2 s (the pad)
    early = [a for s, a in zip(sec, c["alt"]) if a is not None and s <= 2.0]
    base = statistics.median(early) if early else next((a for a in c["alt"] if a is not None), None)
    rel = [None if a is None or base is None else a - base for a in c["alt"]]
    amag = [None if x is None or y is None or z is None else math.sqrt(x * x + y * y + z * z)
            for x, y, z in zip(c["ax"], c["ay"], c["az"])]
    rot = [None if x is None or y is None or z is None else math.sqrt(x * x + y * y + z * z)
           for x, y, z in zip(c["gx"], c["gy"], c["gz"])]

    def peak(series):
        pts = [(v, s) for v, s in zip(series, sec) if v is not None]
        return max(pts, key=lambda p: p[0]) if pts else None  # first time reached

    boost = start = None
    for s, a in zip(sec, amag):
        if a is not None and a >= BOOST_G:
            start = s if start is None else start
            if (s - start) * 1000 >= BOOST_MS:
                boost = start
                break
        else:
            start = None

    return {
        "sec": sec, "rel": rel, "amag": amag, "rot": rot, "duration": duration,
        "rows": len(t), "bad_rows": bad,
        "rate": (len(t) - 1) / duration if duration > 0 else 0.0,
        "gaps": sum(1 for d in steps if d > GAP_MS), "max_gap": max(steps),
        "time_backwards": sum(1 for d in steps if d < 0),
        "imu_missing": sum(1 for v in c["az"] if v is None),
        "baro_missing": sum(1 for v in c["alt"] if v is None),
        "max_alt": peak(rel), "max_acc": peak(amag), "max_rot": peak(rot), "boost": boost,
    }


def _ticks(lo: float, hi: float, n: int = 5) -> list[float]:
    raw = (hi - lo) / n
    mag = 10 ** math.floor(math.log10(raw))
    step = next(m * mag for m in (1, 2, 5, 10) if m * mag >= raw)
    first = math.ceil(lo / step) * step
    return [first + i * step for i in range(int((hi - first) / step) + 1)]


def chart(title: str, unit: str, sec: list, series: list[tuple[str, str, list]],
          mark: float | None = None) -> str:
    W, H, L, R, T, B = 900, 230, 62, 12, 10, 26
    vals = [v for _, _, s in series for v in s if v is not None]
    if not vals:
        return f"<h2>{title}</h2><p>No valid readings.</p>"
    lo, hi = min(vals), max(vals)
    if hi - lo < 1e-6:
        lo, hi = lo - 1, hi + 1
    pad = (hi - lo) * 0.06
    lo, hi = lo - pad, hi + pad
    end = max(sec[-1], 1e-3)

    def x(s):
        return L + (W - L - R) * s / end

    def y(v):
        return T + (H - T - B) * (hi - v) / (hi - lo)

    out = [f'<svg viewBox="0 0 {W} {H}">']
    for v in _ticks(lo, hi):
        out.append(f'<line class="g" x1="{L}" x2="{W - R}" y1="{y(v):.1f}" y2="{y(v):.1f}"/>'
                   f'<text x="{L - 6}" y="{y(v) + 4:.1f}" text-anchor="end">{v:g}</text>')
    for s in _ticks(0, end, 10):
        out.append(f'<line class="g" y1="{T}" y2="{H - B}" x1="{x(s):.1f}" x2="{x(s):.1f}"/>'
                   f'<text x="{x(s):.1f}" y="{H - 8}" text-anchor="middle">{s:g}</text>')
    out.append(f'<rect class="f" x="{L}" y="{T}" width="{W - L - R}" height="{H - T - B}"/>')
    n = len(sec)
    size = max(1, n // 900)  # keep min and max of each bucket so spikes survive
    for _, color, s in series:
        segs, cur = [], []
        for i in range(0, n, size):
            idx = [j for j in range(i, min(i + size, n)) if s[j] is not None]
            if not idx:  # a real hole in the data stays a hole in the line
                if cur:
                    segs.append(cur)
                cur = []
                continue
            pick = sorted({min(idx, key=s.__getitem__), max(idx, key=s.__getitem__)})
            cur += [f"{x(sec[j]):.1f},{y(s[j]):.1f}" for j in pick]
        if cur:
            segs.append(cur)
        out += [f'<polyline stroke="{color}" points="{" ".join(g)}"/>' for g in segs]
    if mark is not None:
        out.append(f'<line class="m" x1="{x(mark):.1f}" x2="{x(mark):.1f}" y1="{T}" y2="{H - B}"/>')
    out.append("</svg>")
    key = "".join(f'<span><i style="background:{c}"></i>{n_}</span>' for n_, c, _ in series if n_)
    return f"<h2>{title} <small>{unit}, against seconds</small> {key}</h2>{''.join(out)}"


STYLE = """
body{font:14px/1.45 Bahnschrift,'DIN Alternate',Arial,sans-serif;color:#111;background:#fff;
     max-width:900px;margin:28px auto;padding:0 16px}
h1{font-size:22px;margin:0;border-bottom:3px solid #111;padding-bottom:4px}
h2{font-size:14px;margin:22px 0 4px;border-bottom:1px solid #111}
small{font-weight:normal;color:#555}
table{border-collapse:collapse;width:100%}
td{border-bottom:1px solid #ccc;padding:3px 0}
td+td{text-align:right;white-space:nowrap;padding-left:12px;font-family:Consolas,monospace}
.cols{display:flex;gap:40px}.cols>div{flex:1}
svg{width:100%;display:block}svg text{font:11px Consolas,monospace;fill:#333}
polyline{fill:none;stroke-width:1.1}
.g{stroke:#ddd}.f{fill:none;stroke:#111}.m{stroke:#111;stroke-dasharray:4 3}
span{font-weight:normal;margin-left:14px}i{display:inline-block;width:14px;height:3px;
margin-right:4px;vertical-align:middle}
@media print{body{margin:0}svg{break-inside:avoid}}
"""


def render(path: Path) -> str:
    c, bad = load(path)
    s = summarize(c, bad)
    sec = s["sec"]

    def at(pk, fmt):
        return "no data" if pk is None else f"{fmt.format(pk[0])} at {pk[1]:.2f} s"

    def table(rows):
        return "<table>" + "".join(f"<tr><td>{a}</td><td>{b}</td></tr>" for a, b in rows) + "</table>"

    flight = [
        ("Highest point above start (barometer)", at(s["max_alt"], "{:.1f} m")),
        ("Peak acceleration", at(s["max_acc"], "{:.2f} g")),
        ("Peak rotation rate", at(s["max_rot"], "{:.0f} deg/s")),
        (f"Thrust (over {BOOST_G:g} g for {BOOST_MS} ms)",
         "none found" if s["boost"] is None else f"starts {s['boost']:.2f} s"),
    ]
    health = [
        ("Length", f"{s['duration']:.1f} s"),
        ("Rows / average rate", f"{s['rows']} / {s['rate']:.1f} Hz"),
        (f"Gaps over {GAP_MS} ms / longest", f"{s['gaps']} / {s['max_gap']:.0f} ms"),
        ("Rows missing IMU / barometer", f"{s['imu_missing']} / {s['baro_missing']}"),
        ("Unreadable rows", f"{s['bad_rows']}"),
    ]
    if s["time_backwards"]:
        health.append(("Clock went backwards", f"{s['time_backwards']} times"))
    m = s["boost"]
    red, green, blue = "#b3261e", "#1d6b3a", "#1f4e9c"
    charts = [
        chart("Altitude above start", "m", sec, [("", "#111", s["rel"])], m),
        chart("Acceleration", "g", sec, [("X", red, c["ax"]), ("Y", green, c["ay"]),
                                         ("Z", blue, c["az"])], m),
        chart("Rotation rate", "deg/s", sec, [("X", red, c["gx"]), ("Y", green, c["gy"]),
                                              ("Z", blue, c["gz"])], m),
        chart("Pressure", "hPa", sec, [("", "#111", c["p"])], m),
        chart("Temperature", "deg C", sec, [("", "#111", c["temp"])], m),
    ]
    name = html.escape(path.name)
    return (f"<!doctype html><meta charset='utf-8'><title>{name}</title><style>{STYLE}</style>"
            f"<h1>Flight log {name}</h1><div class='cols'><div><h2>Flight</h2>{table(flight)}</div>"
            f"<div><h2>Recording</h2>{table(health)}</div></div>{''.join(charts)}"
            "<p><small>Barometric altitude is noisy and shifts with weather and airflow. "
            "Thrust detection is a simple threshold.</small></p>")


def main(argv: list[str] | None = None) -> int:
    paths = [Path(a) for a in (sys.argv[1:] if argv is None else argv)]
    app = None
    if not paths:
        from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox

        app = QApplication.instance() or QApplication([])
        picked, _ = QFileDialog.getOpenFileNames(None, "Choose flight logs", "",
                                                 "Flight logs (*.csv *.CSV)")
        paths = [Path(p) for p in picked]
    failures = []
    for p in paths:
        try:
            out = p.with_name(p.stem + "_report.html")
            out.write_text(render(p), encoding="utf-8")
            print(out)
            webbrowser.open(out.resolve().as_uri())
        except (OSError, ValueError) as e:
            failures.append(f"{p.name}: {e}")
    if failures:
        print("\n".join(failures), file=sys.stderr)
        if app:
            QMessageBox.warning(None, "Flight report", "\n".join(failures))
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
