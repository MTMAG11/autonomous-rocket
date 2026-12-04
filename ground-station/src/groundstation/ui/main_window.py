import time

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (QCheckBox, QComboBox, QHBoxLayout, QLabel, QMainWindow,
                               QPushButton, QTabWidget, QVBoxLayout, QWidget)

from groundstation.comms.serial_link import SerialTransport, list_ports
from groundstation.comms.simulated import SimulatedTransport
from groundstation.comms.udp_link import UdpTransport
from groundstation.core import GroundStationCore

from . import theme
from .panels.dashboard import DashboardPanel
from .panels.diagnostics import DiagnosticsPanel
from .panels.sensors import SensorsPanel
from .panels.telemetry import TelemetryPanel
from .widgets import Pill

SIM = "Simulated (development data)"
USB = "USB Serial"
WIFI = "Wi-Fi (join RocketAvionics first)"
SOURCES = [USB, WIFI, SIM]


class MainWindow(QMainWindow):
    def __init__(self, core: GroundStationCore | None = None) -> None:
        super().__init__()
        self.core = core or GroundStationCore()
        self.setWindowTitle("Rocket Ground Station")
        self.resize(1280, 820)
        root = QWidget()
        root.setObjectName("root")
        self.setCentralWidget(root)
        v = QVBoxLayout(root)

        bar = QHBoxLayout()
        title = QLabel("ROCKET GROUND STATION")
        title.setObjectName("bar")
        title.setStyleSheet("font-size:16px; letter-spacing:2px;")
        self.link_pill = Pill("DISCONNECTED", theme.DIM)
        self.fc_label = QLabel("FC: not identified")
        self.sys_pill = Pill("CHECKS INCOMPLETE", theme.DIM)
        self.sim_banner = Pill("SIMULATED DATA", theme.SIM_COLOR)
        self.sim_banner.hide()
        for w in (title, self.link_pill, self.fc_label, self.sys_pill):
            bar.addWidget(w)
        bar.addStretch(1)
        bar.addWidget(self.sim_banner)
        v.addLayout(bar)

        ctl = QHBoxLayout()
        self.source = QComboBox()
        self.source.addItems(SOURCES)
        self.port = QComboBox()
        self.port.setEditable(True)
        self.btn_refresh = QPushButton("Refresh ports")
        self.btn_refresh.clicked.connect(self._refresh_ports)
        self.source.currentTextChanged.connect(self._source_changed)
        self.btn_connect = QPushButton("Connect")
        self.btn_disconnect = QPushButton("Disconnect")
        self.auto = QCheckBox("Auto-reconnect")
        self.auto.setChecked(True)
        self.btn_connect.clicked.connect(self._connect)
        self.btn_disconnect.clicked.connect(self.core.link.disconnect)
        self.auto.toggled.connect(lambda on: setattr(self.core.link, "auto_reconnect", on))
        for w in (QLabel("Source:"), self.source, self.port, self.btn_refresh, self.btn_connect, self.btn_disconnect, self.auto):
            ctl.addWidget(w)
        ctl.addStretch(1)
        v.addLayout(ctl)
        self.msg = QLabel("")
        self.msg.setStyleSheet(f"color:{theme.DIM};")
        self.msg.setWordWrap(True)
        v.addWidget(self.msg)

        self.dash = DashboardPanel(self.core)
        self.sensors = SensorsPanel(self.core)
        self.diag = DiagnosticsPanel(self.core)
        self.tele = TelemetryPanel(self.core)
        tabs = QTabWidget()
        for w, n in ((self.dash, "Dashboard"), (self.sensors, "Sensors"),
                     (self.diag, "Diagnostics"), (self.tele, "Telemetry")):
            tabs.addTab(w, n)
        v.addWidget(tabs, 1)

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(33)

        self._refresh_ports()

    def _refresh_ports(self) -> None:
        ports = list_ports()
        cur = self.port.currentText()
        self.port.clear()
        self.port.addItems(ports)
        pick = cur if cur else ("COM7" if "COM7" in ports else "")
        if pick:
            self.port.setCurrentText(pick)

    def _source_changed(self, text: str) -> None:
        usb = text == USB
        self.port.setVisible(usb)
        self.btn_refresh.setVisible(usb)

    def _connect(self) -> None:
        if self.source.currentText() == USB:
            port = self.port.currentText().strip()
            if not port:
                self.core.link.log("choose a COM port first")
                return
            self.core.link.connect(lambda: SerialTransport(port))
        elif self.source.currentText() == WIFI:
            self.core.link.connect(UdpTransport)
        else:
            self.core.link.connect(SimulatedTransport)

    def tick(self) -> None:
        now = time.monotonic()
        c = self.core
        c.pump(now)
        link = c.link
        self.link_pill.set(link.state.value, theme.LINK_COLOR[link.state])
        st = c.store.status
        live = link.data_is_live
        self.fc_label.setText(f"FC: ESP32  fw {st.fw_version}" if st else "FC: not identified")
        self.fc_label.setStyleSheet("" if live else f"color:{theme.DIM};")
        if link.messages:
            self.msg.setText("Last event: " + link.messages[-1][1])
        o = c.overall
        self.sys_pill.set(o.label, theme.STATE_COLOR[o.state])
        self.sim_banner.setVisible(c.simulated and c.store.latest_at is not None)
        self.btn_disconnect.setEnabled(link.transport is not None or link.state.value == "LOST")
        idx = self.centralWidget().findChild(QTabWidget).currentIndex()
        (self.dash, self.sensors, self.diag, self.tele)[idx].refresh(now)

    def closeEvent(self, e) -> None:
        self.timer.stop()
        self.core.link.disconnect()
        super().closeEvent(e)
