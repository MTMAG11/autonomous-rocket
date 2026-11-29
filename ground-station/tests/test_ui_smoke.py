import os
import time

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")


def test_window_runs_and_shows_stale(tmp_path):
    import pyqtgraph as pg
    from PySide6.QtWidgets import QApplication, QTabWidget

    from groundstation.ui import theme
    from groundstation.ui.main_window import MainWindow

    app = QApplication.instance() or QApplication([])
    app.setStyleSheet(theme.STYLESHEET)
    pg.setConfigOptions(foreground=theme.TEXT)
    win = MainWindow()
    win.show()
    win.source.setCurrentText("Simulated (development data)")
    win._connect()
    tabs = win.centralWidget().findChild(QTabWidget)

    def spin(sec):
        end = time.monotonic() + sec
        while time.monotonic() < end:
            app.processEvents()
            time.sleep(0.01)

    spin(2.5)
    shots = os.environ.get("GS_SHOTS")
    for i, name in enumerate(("dashboard", "sensors", "diagnostics", "telemetry")):
        tabs.setCurrentIndex(i)
        spin(0.2)
        if shots:
            win.grab().save(os.path.join(shots, f"{name}.png"))
    assert win.core.link.data_is_live
    assert win.sim_banner.isVisible() or win.sim_banner.isVisibleTo(win)
    win.core.link.transport.silence(5)
    tabs.setCurrentIndex(1)
    spin(2.0)
    assert win.link_pill.text() == "STALE"
    if shots:
        win.grab().save(os.path.join(shots, "sensors_stale.png"))
    win.close()
