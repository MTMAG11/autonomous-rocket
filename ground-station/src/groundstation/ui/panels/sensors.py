import numpy as np
import pyqtgraph as pg
from PySide6.QtWidgets import (QGridLayout, QHBoxLayout, QLabel, QPushButton, QVBoxLayout,
                               QWidget)

from .. import theme
from ..widgets import Tile

WINDOW_S = 30.0


def _plot(title: str, unit: str, n: int, names: list[str]):
    w = pg.PlotWidget(title=title)
    w.setBackground(theme.PANEL)
    w.showGrid(x=True, y=True, alpha=0.2)
    w.setLabel("left", unit)
    w.setLabel("bottom", "seconds ago")
    w.setXRange(-WINDOW_S, 0)
    w.addLegend(offset=(5, 5))
    curves = [w.plot(pen=pg.mkPen(theme.PLOT_COLORS[i], width=1.5), name=names[i]) for i in range(n)]
    return w, curves


class SensorsPanel(QWidget):
    def __init__(self, core) -> None:
        super().__init__()
        self.core = core
        self.alt_ref: float | None = None
        lay = QVBoxLayout(self)
        row = QGridLayout()
        lay.addLayout(row)
        self.t = {k: Tile(k) for k in ("Pressure hPa", "Temperature C", "Rel. altitude m",
                                       "Accel X g", "Accel Y g", "Accel Z g",
                                       "Gyro X dps", "Gyro Y dps", "Gyro Z dps")}
        for i, t in enumerate(self.t.values()):
            row.addWidget(t, i // 3, i % 3)
        bar = QHBoxLayout()
        lay.addLayout(bar)
        self.status = QLabel("")
        bar.addWidget(self.status, 1)
        zero = QPushButton("Zero altitude")
        zero.setToolTip("Use the current barometric altitude as 0 m (ground-side reference)")
        zero.clicked.connect(self._zero)
        bar.addWidget(zero)
        grid = QGridLayout()
        lay.addLayout(grid, 1)
        self.p_press, (self.c_press,) = _plot("Pressure", "hPa", 1, ["pressure"])
        self.p_temp, self.c_temp = _plot("Temperature", "deg C", 2, ["baro", "imu"])
        self.p_acc, self.c_acc = _plot("Acceleration", "g", 3, ["x", "y", "z"])
        self.p_gyr, self.c_gyr = _plot("Angular velocity", "deg/s", 3, ["x", "y", "z"])
        for i, p in enumerate((self.p_press, self.p_temp, self.p_acc, self.p_gyr)):
            grid.addWidget(p, i // 2, i % 2)

    def _zero(self) -> None:
        s = self.core.store
        if self.core.link.data_is_live and s.latest and s.latest.bmp_ok:
            self.alt_ref = s.latest.altitude_m

    def refresh(self, now: float) -> None:
        st = self.core.store
        live = self.core.link.data_is_live and st.is_fresh(now)
        p = st.latest
        dim = theme.DIM
        if p is None:
            for t in self.t.values():
                t.set("--", dim)
            self.status.setText("No data received yet.")
        else:
            col = theme.TEXT if live else dim
            ok_b = live and p.bmp_ok
            ok_i = live and p.imu_ok
            cb, ci = (theme.TEXT if ok_b else dim), (theme.TEXT if ok_i else dim)
            T = self.t
            T["Pressure hPa"].set(f"{p.pressure_hpa:.2f}" if p.bmp_ok else "n/a", cb)
            T["Temperature C"].set(f"{p.bmp_temp_c:.2f}" if p.bmp_ok else "n/a", cb)
            if self.alt_ref is None:
                T["Rel. altitude m"].set("not zeroed", dim)
            else:
                T["Rel. altitude m"].set(f"{p.altitude_m - self.alt_ref:+.2f}" if p.bmp_ok else "n/a", cb)
            for name, v in zip(("Accel X g", "Accel Y g", "Accel Z g"), p.accel):
                T[name].set(f"{v:+.3f}" if p.imu_ok else "n/a", ci)
            for name, v in zip(("Gyro X dps", "Gyro Y dps", "Gyro Z dps"), p.gyro):
                T[name].set(f"{v:+.2f}" if p.imu_ok else "n/a", ci)
            age = st.age(now)
            rate = st.stats.rate_hz(now)
            if live:
                self.status.setText(f"LIVE   {rate:.1f} packets/s   last packet {age * 1000:.0f} ms ago")
                self.status.setStyleSheet(f"color:{theme.STATE_COLOR[theme.CheckState.VERIFIED]};")
            else:
                self.status.setText(f"NOT LIVE   last values are {age:.1f} s old; shown dimmed, history kept")
                self.status.setStyleSheet(f"color:{theme.STATE_COLOR[theme.CheckState.FAILED]};")
        self._plots(now, live)

    def _plots(self, now: float, live: bool) -> None:
        st = self.core.store
        if not st.t:
            return
        x = np.fromiter(st.t, float, len(st.t)) - now
        m = x >= -WINDOW_S
        x = x[m]
        s = st.series

        def arr(k):
            return np.fromiter(s[k], float, len(s[k]))[m]

        self.c_press.setData(x, arr("pressure_hpa"))
        self.c_temp[0].setData(x, arr("bmp_temp_c"))
        self.c_temp[1].setData(x, arr("imu_temp_c"))
        for c, k in zip(self.c_acc, ("ax", "ay", "az")):
            c.setData(x, arr(k))
        for c, k in zip(self.c_gyr, ("gx", "gy", "gz")):
            c.setData(x, arr(k))
        for p in (self.p_press, self.p_temp, self.p_acc, self.p_gyr):
            p.setBackground(theme.PANEL if live else "#1d1a1a")
