"""Entry point for the Backtrack (AniGit) GUI."""

from __future__ import annotations

import sys
from pathlib import Path

# Allow running directly via `python src/anigit_gui/app.py` as well as `python -m anigit_gui.app`
_SRC_DIR = str(Path(__file__).resolve().parent.parent)
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from PySide6.QtWidgets import QApplication

from anigit_gui.fake_backend import FakeBackend
from anigit_gui.main_window import MainWindow


def main() -> None:
    app = QApplication(sys.argv)
    app.setApplicationName("Backtrack")
    backend = FakeBackend()
    window = MainWindow(backend)
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
