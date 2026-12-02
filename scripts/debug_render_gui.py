"""Render MainWindow and FloatingPanel offscreen and save screenshots to examine visual polish."""

import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, os.path.abspath("."))

from PySide6.QtWidgets import QApplication
from gui.main_window import MainWindow
from gui.floating_panel import FloatingControlPanel
from config.settings import get_settings

ARTIFACT_DIR = Path(tempfile.gettempdir()) / "headmouseai_verify_screenshots"
ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)


def capture_widget(widget, filename):
    widget.show()
    widget.repaint()
    QApplication.processEvents()
    pixmap = widget.grab()

    os.makedirs("scratch_ui", exist_ok=True)
    local_path = os.path.join("scratch_ui", filename)
    pixmap.save(local_path)

    art_path = ARTIFACT_DIR / filename
    pixmap.save(str(art_path))
    print(f"Saved: {local_path} and {art_path} ({pixmap.width()}x{pixmap.height()})")


def main():
    app = QApplication.instance() or QApplication(sys.argv)
    settings = get_settings()

    win = MainWindow(settings)
    win.resize(1280, 840)

    # 1. Main window Tab 0: Dashboard
    win.tabs.setCurrentIndex(0)
    capture_widget(win, "main_window_tab0_dashboard.png")

    # 2. Main window Tab 1: Head Mouse
    win.tabs.setCurrentIndex(1)
    capture_widget(win, "main_window_tab1_headmouse.png")

    # 3. Main window Tab 2: Settings
    win.tabs.setCurrentIndex(2)
    capture_widget(win, "main_window_tab2_settings.png")

    # 5. Floating Panel (Compact)
    panel = FloatingControlPanel(settings)
    capture_widget(panel, "floating_panel_compact.png")

    # 6. Floating Panel (Expanded)
    panel.toggle_compact_mode()
    capture_widget(panel, "floating_panel_expanded.png")

    win.close()
    panel.close()
    app.quit()
    sys.exit(0)


if __name__ == "__main__":
    main()
