"""Pre-launch checklist: one row per item."""
from PySide6.QtWidgets import QGridLayout, QLabel, QVBoxLayout, QWidget

from groundstation.diagnostics.engine import DISCLAIMER

from .. import theme

ROWS = [("link", "TELEMETRY"), ("bmp", "BMP388"), ("imu", "ICM42688-P"), ("sd", "SD CARD"),
        ("log", "LOGGING"), ("errors", "SENSOR ERRORS"), ("battery", "BATTERY")]
MONO = "font-family:Consolas,monospace; font-size:17px;"


class DashboardPanel(QWidget):
    def __init__(self, core) -> None:
        super().__init__()
        self.core = core
        lay = QVBoxLayout(self)
        self.health = QLabel()
        lay.addWidget(self.health)
        grid = QGridLayout()
        grid.setHorizontalSpacing(0)
        grid.setVerticalSpacing(0)
        grid.setColumnStretch(2, 1)
        lay.addLayout(grid)
        self.cells: dict[str, tuple[QLabel, QLabel]] = {}
        for row, (key, name) in enumerate(ROWS + [("fw", "FIRMWARE"), ("up", "UPTIME")]):
            labels = QLabel(name), QLabel("--"), QLabel("")
            for col, w in enumerate(labels):
                w.setStyleSheet(self._style(theme.TEXT))
                w.setMinimumWidth((190, 190, 0)[col])
                grid.addWidget(w, row, col)
            self.cells[key] = labels[1], labels[2]
        lay.addStretch(1)
        note = QLabel(DISCLAIMER)
        note.setWordWrap(True)
        note.setStyleSheet(f"color:{theme.DIM}; font-size:12px;")
        lay.addWidget(note)

    @staticmethod
    def _style(color: str) -> str:
        return f"{MONO} color:{color}; border-bottom:1px solid #262626; padding:6px 4px;"

    def _set(self, key: str, value: str, color: str, detail: str = "") -> None:
        v, d = self.cells[key]
        v.setText(value)
        v.setStyleSheet(self._style(color))
        d.setText(detail)

    def refresh(self, now: float) -> None:
        c = self.core
        o = c.overall
        self.health.setText(o.label)
        self.health.setStyleSheet(f"{MONO} font-size:22px; color:{theme.STATE_COLOR[o.state]};"
                                  f"border:2px solid {theme.STATE_COLOR[o.state]}; padding:6px 10px;")
        for r in c.checks:
            if r.key in self.cells:
                word = theme.STATE_TEXT[r.state] + (" (SIM)" if r.simulated else "")
                self._set(r.key, word, theme.STATE_COLOR[r.state], r.detail)
        st = c.store.status
        col = theme.TEXT if c.link.data_is_live and c.store.status_fresh(now) else theme.DIM
        if st:
            s = st.uptime_ms // 1000
            self._set("fw", st.fw_version, col)
            self._set("up", f"{s // 3600:02d}:{s % 3600 // 60:02d}:{s % 60:02d}", col)
        else:
            self._set("fw", "--", theme.DIM)
            self._set("up", "--", theme.DIM)
