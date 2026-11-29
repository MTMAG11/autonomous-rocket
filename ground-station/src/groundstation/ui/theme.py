"""Colors and stylesheet (dark, engineering-console look)."""
from groundstation.comms.manager import LinkState
from groundstation.diagnostics.engine import CheckState

BG = "#10141a"
PANEL = "#171d26"
BORDER = "#2a3342"
TEXT = "#d5dbe5"
DIM = "#7c8798"

STATE_COLOR = {
    CheckState.VERIFIED: "#2fbf71",
    CheckState.UNVERIFIED: "#7c8798",
    CheckState.WARNING: "#e8a317",
    CheckState.FAILED: "#e5484d",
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
SIM_COLOR = "#b06cf0"
PLOT_COLORS = ["#4ea8ff", "#2fbf71", "#e8a317", "#e5484d"]

STYLESHEET = f"""
* {{ font-family: 'Segoe UI', 'Inter', sans-serif; font-size: 13px; color: {TEXT}; }}
QMainWindow, QWidget#root {{ background: {BG}; }}
QTabWidget::pane {{ border: 1px solid {BORDER}; background: {BG}; top: -1px; }}
QTabBar::tab {{ background: {PANEL}; padding: 7px 18px; border: 1px solid {BORDER};
               border-bottom: none; color: {DIM}; }}
QTabBar::tab:selected {{ color: {TEXT}; background: {BG}; border-top: 2px solid #4ea8ff; }}
QFrame#tile {{ background: {PANEL}; border: 1px solid {BORDER}; border-radius: 3px; }}
QLabel#tileTitle {{ color: {DIM}; font-size: 11px; letter-spacing: 1px; }}
QLabel#tileValue {{ font-family: 'Consolas', monospace; font-size: 20px; }}
QLabel#bar {{ font-weight: 600; }}
QPushButton {{ background: {PANEL}; border: 1px solid {BORDER}; padding: 5px 12px; border-radius: 3px; }}
QPushButton:hover {{ border-color: #4ea8ff; }}
QPushButton:disabled {{ color: {DIM}; }}
QPlainTextEdit, QTableWidget, QComboBox {{ background: {PANEL}; border: 1px solid {BORDER};
    font-family: 'Consolas', monospace; }}
QHeaderView::section {{ background: {PANEL}; color: {DIM}; border: none; padding: 4px; }}
QGroupBox {{ border: 1px solid {BORDER}; margin-top: 10px; padding-top: 8px; }}
QGroupBox::title {{ subcontrol-origin: margin; left: 8px; color: {DIM}; }}
"""
