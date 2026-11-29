from PySide6.QtCore import Qt
from PySide6.QtWidgets import QGridLayout, QLabel, QVBoxLayout, QWidget

from groundstation.diagnostics.engine import DISCLAIMER

from .. import theme
from ..widgets import Pill, Tile

ORDER = ["link", "bmp", "imu", "sd", "log", "battery"]


class DashboardPanel(QWidget):
    def __init__(self, core) -> None:
        super().__init__()
        self.core = core
        lay = QVBoxLayout(self)
        self.health = Pill("CHECKS INCOMPLETE", theme.DIM)
        self.health.setStyleSheet(self.health.styleSheet() + "font-size:26px; padding:14px;")
        lay.addWidget(self.health)
        note = QLabel(DISCLAIMER)
        note.setWordWrap(True)
        note.setStyleSheet(f"color:{theme.DIM}; font-size:12px;")
        lay.addWidget(note)
        grid = QGridLayout()
        lay.addLayout(grid)
        self.tiles: dict[str, Tile] = {}
        names = {"link": "Telemetry", "bmp": "BMP388", "imu": "ICM42688-P", "sd": "SD card",
                 "log": "Data logging", "battery": "Battery"}
        for i, k in enumerate(ORDER):
            t = Tile(names[k], with_detail=True)
            self.tiles[k] = t
            grid.addWidget(t, i // 3, i % 3)
        self.fw = Tile("Firmware")
        self.uptime = Tile("Uptime")
        self.errors = Tile("Sensor errors", with_detail=True)
        grid.addWidget(self.fw, 2, 0)
        grid.addWidget(self.uptime, 2, 1)
        grid.addWidget(self.errors, 2, 2)
        lay.addStretch(1)

    def refresh(self, now: float) -> None:
        c = self.core
        o = c.overall
        self.health.set(o.label, theme.STATE_COLOR[o.state])
        self.health.setStyleSheet(self.health.styleSheet() + "font-size:26px; padding:14px;")
        by = {r.key: r for r in c.checks}
        for k, tile in self.tiles.items():
            r = by.get(k)
            if r is None:
                continue
            word = theme.STATE_TEXT[r.state] + (" (SIM)" if r.simulated else "")
            tile.set(word, theme.STATE_COLOR[r.state], r.detail)
        st = c.store.status
        live = c.link.data_is_live and c.store.status_fresh(now)
        self.fw.set(st.fw_version if st else "--", theme.TEXT if live else theme.DIM)
        if st:
            s = st.uptime_ms // 1000
            self.uptime.set(f"{s // 3600:02d}:{s % 3600 // 60:02d}:{s % 60:02d}",
                            theme.TEXT if live else theme.DIM)
        else:
            self.uptime.set("--", theme.DIM)
        e = by.get("errors")
        if e:
            self.errors.set(theme.STATE_TEXT[e.state], theme.STATE_COLOR[e.state], e.detail)
