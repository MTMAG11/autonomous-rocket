import sys


def main() -> int:
    import pyqtgraph as pg
    from PySide6.QtWidgets import QApplication

    from groundstation.ui import theme
    from groundstation.ui.main_window import MainWindow

    app = QApplication(sys.argv)
    app.setStyleSheet(theme.STYLESHEET)
    pg.setConfigOptions(antialias=False, foreground=theme.TEXT)
    win = MainWindow()
    win.show()
    return app.exec()
