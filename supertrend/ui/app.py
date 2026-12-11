import sys

from PyQt5.QtCore import Qt
from PyQt5.QtGui import QIcon
from PyQt5.QtWidgets import QApplication

from ..settings import INK_COLOR, PACKAGE_DIR, RAIL_BG
from .theme import STYLE
from .window import MainWindow


def darken_title_bar(window):
    if sys.platform != 'win32' or QApplication.platformName() != 'windows':
        return
    from ctypes import WinDLL, byref, c_long, c_void_p, sizeof
    from ctypes.wintypes import DWORD, HWND

    set_attribute = WinDLL('dwmapi').DwmSetWindowAttribute
    set_attribute.argtypes = (HWND, DWORD, c_void_p, DWORD)
    set_attribute.restype = c_long
    hwnd = int(window.winId())

    def colorref(hex_color):
        red, green, blue = bytes.fromhex(hex_color[1:])
        return red | (green << 8) | (blue << 16)

    # DWMWA_USE_IMMERSIVE_DARK_MODE, DWMWA_CAPTION_COLOR and DWMWA_TEXT_COLOR.
    for attribute, value in ((20, 1), (35, colorref(RAIL_BG)), (36, colorref(INK_COLOR))):
        setting = DWORD(value)
        set_attribute(hwnd, attribute, byref(setting), sizeof(setting))


def main():
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)
    app = QApplication(sys.argv)
    app.setStyle('Fusion')
    app.setStyleSheet(STYLE)
    app.setWindowIcon(QIcon(str(PACKAGE_DIR / 'assets' / 'supertrend.svg')))
    window = MainWindow()
    darken_title_bar(window)
    window.show()
    sys.exit(app.exec_())
