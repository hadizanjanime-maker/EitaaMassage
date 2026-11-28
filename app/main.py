"""Application entry point."""
import sys
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import Qt
from app.main_window import MainWindow

def main():
    app = QApplication(sys.argv)
    app.setApplicationName("EitaaMassage")
    app.setLayoutDirection(Qt.RightToLeft)
    app.setStyle("Fusion")
    window = MainWindow()
    window.show()
    return app.exec()

if __name__ == "__main__":
    raise SystemExit(main())
