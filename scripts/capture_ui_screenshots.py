"""Capture screenshots of the real VODRIFT PySide6 application for visual review.

The preview run uses an isolated temporary Windows profile so it cannot touch a
developer's normal VODRIFT settings, credentials, VOD library, or publishing queue.
"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))
os.chdir(PROJECT_ROOT)

# Isolate all app data before importing VODRIFT modules.
_preview_profile = Path(tempfile.mkdtemp(prefix="vodrift-ui-preview-"))
os.environ["LOCALAPPDATA"] = str(_preview_profile)
os.environ["APPDATA"] = str(_preview_profile / "Roaming")

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

from app.main import MainWindow


PAGES = [
    (0, "01-dashboard.png"),
    (1, "02-vod-library.png"),
    (3, "03-clip-studio.png"),
    (6, "04-publishing.png"),
    (7, "05-settings.png"),
]


def main() -> int:
    output = Path("artifacts") / "ui-preview"
    output.mkdir(parents=True, exist_ok=True)

    app = QApplication(sys.argv)
    app.setApplicationName("VODRIFT UI Preview")
    window = MainWindow()
    window.resize(1360, 860)
    window.show()
    window.activateWindow()

    index = 0
    failures: list[str] = []

    def capture_next() -> None:
        nonlocal index
        if index >= len(PAGES):
            window.close()
            if window.isVisible():
                QTimer.singleShot(250, capture_next)
            else:
                app.quit()
            return

        page_index, filename = PAGES[index]
        window.show_page(page_index)
        window.repaint()
        app.processEvents()

        image = window.grab()
        destination = output / filename
        if image.isNull() or not image.save(str(destination), "PNG"):
            failures.append(f"Could not capture {filename}")
        else:
            print(f"Captured actual VODRIFT page: {destination} ({image.width()}x{image.height()})")

        index += 1
        QTimer.singleShot(900, capture_next)

    QTimer.singleShot(1800, capture_next)
    exit_code = app.exec()
    if failures:
        print("\n".join(failures), file=sys.stderr)
        return 1
    if len(list(output.glob("*.png"))) != len(PAGES):
        print("Not all VODRIFT page screenshots were captured.", file=sys.stderr)
        return 1
    print(f"Captured {len(PAGES)} real application screenshots in {output}")
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
