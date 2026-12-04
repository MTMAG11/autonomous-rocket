"""Colors and stylesheet: flat instrument panel, square edges, colour only for state."""
from groundstation.comms.manager import LinkState
from groundstation.diagnostics.engine import CheckState

BG = "#000000"
PANEL = "#0b0b0b"
BORDER = "#444444"
TEXT = "#e6e6e6"
DIM = "#808080"

STATE_COLOR = {
    CheckState.VERIFIED: "#33d633",
    CheckState.UNVERIFIED: "#808080",
    CheckState.WARNING: "#ffb000",
    CheckState.FAILED: "#ff3b30",
}
STATE_TEXT = {
    CheckState.VERIFIED: "VERIFIED",
    CheckState.UNVERIFIED: "UNVERIFIED",
    CheckState.WARNING: "WARNING",
    CheckState.FAILED: "FAILED",
}
LINK_COLOR = {
    LinkState.CONNECTED: STATE_COLOR[CheckState.VERIFIED],
    LinkState.CONNECTING: STATE_COLOR[CheckState.WARNING],
    LinkState.STALE: STATE_COLOR[CheckState.FAILED],
    LinkState.LOST: STATE_COLOR[CheckState.FAILED],
    LinkState.DISCONNECTED: STATE_COLOR[CheckState.UNVERIFIED],
}
SIM_COLOR = "#ff55ff"
PLOT_COLORS = ["#ffff55", "#55ffff", "#ff55ff", "#ffffff"]

STYLESHEET = f"""
* {{ font-family: Bahnschrift, 'DIN Alternate', Arial, sans-serif; font-size: 13px; color: {TEXT}; }}
QMainWindow, QWidget#root {{ background: {BG}; }}
QTabWidget::pane {{ border: none; border-top: 1px solid {BORDER}; background: {BG}; }}
QTabBar::tab {{ background: {BG}; padding: 4px 16px; border: 1px solid {BORDER};
               margin-right: -1px; color: {DIM}; }}
QTabBar::tab:selected {{ color: #000; background: #c8c8c8; }}
QFrame#tile {{ background: {BG}; border: 1px solid {BORDER}; }}
QLabel#tileTitle {{ color: {DIM}; font-size: 12px; }}
QLabel#tileValue {{ font-family: Consolas, monospace; font-size: 22px; }}
QPushButton {{ background: #1c1c1c; border: 1px solid #6a6a6a; padding: 3px 12px; }}
QPushButton:hover {{ background: #2c2c2c; }}
QPushButton:pressed {{ background: #c8c8c8; color: #000; }}
QPushButton:disabled {{ color: #555; border-color: #333; }}
QPlainTextEdit, QTableWidget, QComboBox {{ background: {PANEL}; border: 1px solid {BORDER};
    font-family: Consolas, monospace; gridline-color: #222; }}
QHeaderView::section {{ background: {BG}; color: {DIM}; border: none;
    border-bottom: 1px solid {BORDER}; padding: 3px; }}
QGroupBox {{ border: 1px solid {BORDER}; margin-top: 10px; padding-top: 8px; }}
QGroupBox::title {{ subcontrol-origin: margin; left: 8px; color: {DIM}; }}
"""
