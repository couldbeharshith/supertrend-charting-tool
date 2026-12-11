from string import Template

from ..settings import ACCENT_COLOR, CHART_BG, INK_COLOR, RAIL_BG, RULE_COLOR, TEXT_COLOR


STYLE = Template('''
QWidget {
    background: $chart;
    color: $ink;
    font-family: "Segoe UI";
    font-size: 14px;
}
QFrame#sidebar { background: $rail; border-right: 1px solid $rule; }
QFrame#sidebar QLabel, QTabBar, QListWidget { background: $rail; }
QFrame#chartHeader { border-bottom: 1px solid $rule; }
QFrame#sidebarFooter { background: $rail; border-top: 1px solid $rule; }
QLabel#sidebarTitle { font-size: 18px; font-weight: 600; }
QLabel#matchCount { font-size: 12px; color: $text; }
QLabel#chartTitle { font-family: "Bahnschrift"; font-size: 32px; }
QLabel#stateTitle { font-size: 21px; font-weight: 600; }
QLabel#muted, QLabel#stateBody, QLabel#sidebarStatus { color: $text; }
QLabel#sidebarStatus, QLabel#signalSetting, QLabel#signalHeading { font-size: 12px; color: $text; }
QLabel#signalDirection { font-size: 13px; font-weight: 600; }
QLineEdit {
    background: $chart; border: 1px solid $rule; border-radius: 5px;
    padding: 7px 10px; selection-background-color: #343e4a;
}
QLineEdit:focus, QPushButton:focus { border-color: $accent; }
QTabBar::tab {
    color: $text; background: $rail; padding: 5px 7px;
    border: 1px solid transparent; border-radius: 4px; font-size: 12px;
}
QTabBar::tab:selected { color: $ink; background: #30363c; }
QTabBar::tab:hover:!selected { color: $ink; }
QTabBar::tab:focus { color: $accent; }
QListWidget { border: 1px solid transparent; outline: none; padding: 2px 6px; font-size: 13px; }
QListWidget:focus { border-color: $rule; }
QListWidget::item { border-left: 2px solid transparent; padding: 8px 9px; }
QListWidget::item:hover { background: #1d2329; }
QListWidget::item:selected { background: #262d35; border-left-color: $accent; color: $ink; }
QScrollBar:vertical { background: $rail; width: 4px; }
QScrollBar::handle:vertical { background: #48535f; min-height: 26px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: $rail; }
QPushButton {
    background: #20262d; border: 1px solid $rule; border-radius: 2px;
    padding: 5px 10px;
}
QPushButton:hover { background: #2a333d; }
QPushButton#niftyToggle {
    background: transparent; color: $text; border-radius: 4px;
    padding: 3px 7px; font-size: 12px;
}
QPushButton#niftyToggle:checked { background: #343028; color: $accent; border-color: $accent; }
QPushButton#tickerStar { background: transparent; color: $accent; font-size: 20px; padding: 0; }
QPushButton#tickerStar:hover, QPushButton#niftyToggle:hover { background: #2a333d; }
QTabBar QToolButton { background: $rail; border: 0; }
QTabBar::scroller { width: 28px; }
QProgressBar { background: $rule; border: 0; max-height: 2px; }
QProgressBar::chunk { background: $accent; }
''').substitute(chart=CHART_BG, rail=RAIL_BG, rule=RULE_COLOR, ink=INK_COLOR,
                text=TEXT_COLOR, accent=ACCENT_COLOR)
