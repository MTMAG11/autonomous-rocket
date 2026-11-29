import datetime as dt
import time

from PySide6.QtWidgets import (QCheckBox, QFileDialog, QGridLayout, QGroupBox, QHBoxLayout,
                               QLabel, QPushButton, QSlider, QVBoxLayout, QWidget)
from PySide6.QtCore import Qt

from .. import theme
from ..widgets import Tile


class TelemetryPanel(QWidget):
    def __init__(self, core) -> None:
        super().__init__()
        self.core = core
        lay = QVBoxLayout(self)
        g = QGridLayout()
        lay.addLayout(g)
        self.t = {k: Tile(k, with_detail=(k == "Last packet")) for k in
                  ("Packet rate", "Packet loss", "Link", "Last packet", "Corrupt / malformed",
                   "Connection quality")}
        for i, t in enumerate(self.t.values()):
            g.addWidget(t, i // 3, i % 3)

        exp = QPushButton("Export received telemetry to CSV...")
        exp.clicked.connect(self._export)
        self.exp_label = QLabel("")
        h = QHBoxLayout()
        h.addWidget(exp)
        h.addWidget(self.exp_label, 1)
        lay.addLayout(h)

        self.sim = QGroupBox("Simulator fault injection (only active for the simulated source)")
        sv = QGridLayout(self.sim)
        self.drop = self._slider(sv, 0, "Packet drop %", 50)
        self.corrupt = self._slider(sv, 1, "Corrupt frames %", 30)
        self.garbage = self._slider(sv, 2, "Garbage bytes %", 30)
        btn = QPushButton("Radio silence 5 s")
        btn.clicked.connect(lambda: self._sim(lambda s: s.silence(5)))
        btn2 = QPushButton("Unplug device")
        btn2.clicked.connect(lambda: self._sim(lambda s: s.unplug()))
        sv.addWidget(btn, 0, 3)
        sv.addWidget(btn2, 1, 3)
        self.cb = {}
        for i, (k, label) in enumerate((("imu_fault", "IMU fault"), ("bmp_fault", "BMP fault"),
                                        ("sd_fault", "SD fault"))):
            c = QCheckBox(label)
            c.toggled.connect(lambda v, k=k: self._sim(lambda s: setattr(s, k, v)))
            sv.addWidget(c, 3, i)
            self.cb[k] = c
        lay.addWidget(self.sim)
        lay.addStretch(1)

    def _slider(self, grid, row, label, maxv):
        grid.addWidget(QLabel(label), row, 0)
        s = QSlider(Qt.Horizontal)
        s.setRange(0, maxv)
        val = QLabel("0")
        s.valueChanged.connect(lambda v: val.setText(str(v)))
        key = {"Packet drop %": "drop_prob", "Corrupt frames %": "corrupt_prob",
               "Garbage bytes %": "garbage_prob"}[label]
        s.valueChanged.connect(lambda v: self._sim(lambda sim: setattr(sim, key, v / 100.0)))
        grid.addWidget(s, row, 1)
        grid.addWidget(val, row, 2)
        return s

    def _sim(self, fn) -> None:
        t = self.core.link.transport
        if t is not None and t.is_simulated:
            fn(t)

    def _export(self) -> None:
        name = f"telemetry_{dt.datetime.now():%Y%m%d_%H%M%S}.csv"
        path, _ = QFileDialog.getSaveFileName(self, "Export CSV", name, "CSV (*.csv)")
        if path:
            n = self.core.recorder.export(path)
            self.exp_label.setText(f"Exported {n} rows to {path}")

    def refresh(self, now: float) -> None:
        c = self.core
        s = c.store.stats
        link = c.link
        live = link.data_is_live
        sim = link.transport is not None and link.transport.is_simulated
        self.sim.setEnabled(sim)
        self.t["Packet rate"].set(f"{s.rate_hz(now):.1f} /s" if live else "0.0 /s")
        lp = s.loss_pct
        self.t["Packet loss"].set("--" if lp is None else f"{lp:.1f} %",
                                  theme.TEXT if lp is None or lp < 5 else
                                  theme.STATE_COLOR[theme.CheckState.WARNING],
                                  )
        self.t["Link"].set(link.state.value, theme.LINK_COLOR[link.state])
        age = c.store.age(now)
        if age is None:
            self.t["Last packet"].set("never", theme.DIM, "")
        else:
            wall = time.strftime("%H:%M:%S", time.localtime(time.time() - age))
            self.t["Last packet"].set(f"{age:.1f} s ago", theme.TEXT if live else theme.DIM, wall)
        self.t["Corrupt / malformed"].set(f"{s.crc_errors} / {s.malformed}")
        if lp is None or not live:
            self.t["Connection quality"].set("unknown", theme.DIM)
        else:
            q = max(0.0, 100.0 - lp - 100.0 * (s.crc_errors + s.malformed) / max(1, s.sensor_rx))
            self.t["Connection quality"].set(f"{q:.0f} %")
