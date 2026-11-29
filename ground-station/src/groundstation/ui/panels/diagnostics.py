import time

from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QAbstractItemView, QGroupBox, QHBoxLayout, QLabel, QPlainTextEdit,
                               QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from groundstation.diagnostics.engine import DISCLAIMER

from .. import theme


class DiagnosticsPanel(QWidget):
    def __init__(self, core) -> None:
        super().__init__()
        self.core = core
        lay = QVBoxLayout(self)
        note = QLabel(DISCLAIMER)
        note.setWordWrap(True)
        note.setStyleSheet(f"color:{theme.STATE_COLOR[theme.CheckState.WARNING]};")
        lay.addWidget(note)
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["Component", "Status", "Detail"])
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setColumnWidth(0, 200)
        self.table.setColumnWidth(1, 150)
        self.table.verticalHeader().hide()
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionMode(QAbstractItemView.NoSelection)
        lay.addWidget(self.table, 2)
        row = QHBoxLayout()
        lay.addLayout(row, 1)
        g1 = QGroupBox("Error counters / communication")
        v1 = QVBoxLayout(g1)
        self.counters = QLabel("")
        self.counters.setStyleSheet("font-family:Consolas,monospace;")
        v1.addWidget(self.counters)
        v1.addStretch(1)
        row.addWidget(g1, 1)
        g2 = QGroupBox("System messages")
        v2 = QVBoxLayout(g2)
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        v2.addWidget(self.log)
        row.addWidget(g2, 2)
        self._nmsg = 0

    def refresh(self, now: float) -> None:
        res = self.core.checks
        if self.table.rowCount() != len(res):
            self.table.setRowCount(len(res))
        for i, r in enumerate(res):
            word = theme.STATE_TEXT[r.state] + (" (SIM)" if r.simulated else "")
            for j, text in enumerate((r.name, word, r.detail)):
                it = self.table.item(i, j)
                if it is None:
                    it = QTableWidgetItem()
                    self.table.setItem(i, j, it)
                it.setText(text)
                if j == 1:
                    it.setForeground(QColor(theme.STATE_COLOR[r.state]))
        s = self.core.store.stats
        st = self.core.store.status
        lines = [
            f"Sensor packets    {s.sensor_rx}",
            f"Status packets    {s.status_rx}",
            f"CRC errors        {s.crc_errors}",
            f"Malformed         {s.malformed}",
            f"Discarded bytes   {s.discarded_bytes}",
            f"Seq gaps (lost)   {s.seq_lost}",
        ]
        if st:
            lines += ["", "Reported by rocket (since boot):",
                      f"IMU failures      {st.imu_failures}",
                      f"BMP failures      {st.bmp_failures}",
                      f"Timing gaps       {st.timing_gaps}"]
        self.counters.setText("\n".join(lines))
        msgs = self.core.link.messages
        if len(msgs) != self._nmsg:
            self._nmsg = len(msgs)
            self.log.setPlainText("\n".join(
                f"{time.strftime('%H:%M:%S', time.localtime(t))}  {m}" for t, m in msgs[-100:]))
            self.log.verticalScrollBar().setValue(self.log.verticalScrollBar().maximum())
