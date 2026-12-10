"""VODRIFT Studio desktop application — Phase 1."""
from __future__ import annotations
import sys
from pathlib import Path
from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices, QIcon
from PySide6.QtWidgets import (
    QApplication, QFileDialog, QFrame, QHBoxLayout, QLabel, QLineEdit,
    QMainWindow, QMessageBox, QPushButton, QComboBox, QStackedWidget,
    QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget, QHeaderView,
    QFormLayout,
)
from app.config import load_settings, save_settings
from app.hardware import detect_hardware, recommended_profile
from app.services.database import Database
from app.services.media import VIDEO_SUFFIXES, probe_duration
from app.ui.theme import APP_STYLE

ROOT = Path(__file__).resolve().parent.parent

def panel() -> QFrame:
    frame = QFrame()
    frame.setObjectName("panel")
    frame.setFrameShape(QFrame.Shape.StyledPanel)
    return frame

def heading(text: str) -> QLabel:
    label = QLabel(text)
    label.setObjectName("pageTitle")
    return label

class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("VODRIFT Studio")
        self.setMinimumSize(980, 650)
        icon = ROOT / "assets" / "icons" / "vodrift.svg"
        if icon.exists(): self.setWindowIcon(QIcon(str(icon)))
        self.db = Database()
        self.settings = load_settings()
        self.hardware = detect_hardware()
        self.profile = recommended_profile(self.hardware)
        self.stack = QStackedWidget()
        self.nav_buttons: dict[str, QPushButton] = {}
        self._build_shell()
        self._build_pages()
        self.setStyleSheet(APP_STYLE)
        self.show_page(0)

    def _build_shell(self) -> None:
        root = QWidget()
        root.setObjectName("root")
        outer = QHBoxLayout(root)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        sidebar = QFrame()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(220)
        side = QVBoxLayout(sidebar)
        side.setContentsMargins(17, 24, 17, 18)
        brand = QLabel("VODRIFT")
        brand.setObjectName("brand")
        tagline = QLabel("YOUR STREAM. IN MOTION.")
        tagline.setObjectName("tagline")
        side.addWidget(brand)
        side.addWidget(tagline)
        side.addSpacing(30)
        for index, (name, label) in enumerate([
            ("Overview", "⌂   Overview"), ("VOD Library", "▤   VOD Library"),
            ("Hardware", "◈   Hardware"), ("Settings", "⚙   Settings"),
        ]):
            button = QPushButton(label)
            button.setObjectName("nav")
            button.setCheckable(True)
            button.clicked.connect(lambda checked=False, i=index: self.show_page(i))
            self.nav_buttons[name] = button
            side.addWidget(button)
        side.addStretch(1)
        foot = QLabel("PHASE 1  •  LOCAL STUDIO")
        foot.setObjectName("muted")
        side.addWidget(foot)
        outer.addWidget(sidebar)
        outer.addWidget(self.stack, 1)
        self.setCentralWidget(root)

    def _build_pages(self) -> None:
        self.stack.addWidget(self._overview_page())
        self.stack.addWidget(self._library_page())
        self.stack.addWidget(self._hardware_page())
        self.stack.addWidget(self._settings_page())

    def show_page(self, index: int) -> None:
        self.stack.setCurrentIndex(index)
        for i, button in enumerate(self.nav_buttons.values()):
            button.setChecked(i == index)
        if index == 0: self.refresh_overview()
        if index == 1: self.refresh_library()
        if index == 2: self.refresh_hardware()

    def _page(self, title: str, subtitle: str = "") -> tuple[QWidget, QVBoxLayout]:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(30, 27, 30, 28)
        layout.setSpacing(16)
        layout.addWidget(heading(title))
        if subtitle:
            sub = QLabel(subtitle)
            sub.setObjectName("muted")
            layout.addWidget(sub)
        return page, layout

    def _overview_page(self) -> QWidget:
        page, layout = self._page("Welcome back.", "Your creator workspace. Import a recording to get started.")
        cards = QHBoxLayout()
        self.stat_vods = self._stat_card("VODs in library", "0")
        self.stat_profile = self._stat_card("Processing profile", self.settings.get("profile", "Auto"))
        self.stat_gpu = self._stat_card("GPU detected", "Checking…")
        for card in (self.stat_vods, self.stat_profile, self.stat_gpu): cards.addWidget(card)
        layout.addLayout(cards)
        hero = panel()
        hero_layout = QVBoxLayout(hero)
        hero_layout.setContentsMargins(22, 20, 22, 20)
        hero_title = QLabel("Turn long streams into moments worth sharing.")
        hero_title.setStyleSheet("font-size: 20px; font-weight: 700;")
        hero_copy = QLabel("Your local VOD library is ready. Twitch importing, AI highlight detection and clip editing arrive in later milestones.")
        hero_copy.setObjectName("muted")
        hero_copy.setWordWrap(True)
        import_button = QPushButton("＋  Import videos")
        import_button.setObjectName("primary")
        import_button.clicked.connect(self.import_videos)
        browse_button = QPushButton("Open VOD library")
        browse_button.clicked.connect(lambda: self.show_page(1))
        actions = QHBoxLayout()
        actions.addWidget(import_button)
        actions.addWidget(browse_button)
        actions.addStretch(1)
        hero_layout.addWidget(hero_title)
        hero_layout.addWidget(hero_copy)
        hero_layout.addSpacing(8)
        hero_layout.addLayout(actions)
        layout.addWidget(hero)
        recent = panel()
        recent_layout = QVBoxLayout(recent)
        recent_layout.setContentsMargins(18, 15, 18, 15)
        recent_layout.addWidget(QLabel("Getting started"))
        for line in ["01  Import local recordings into your library",
                     "02  Review your hardware profile and output folder",
                     "03  Keep original VOD files safe — VODRIFT only stores their paths and metadata"]:
            item = QLabel(line)
            item.setObjectName("muted")
            recent_layout.addWidget(item)
        layout.addWidget(recent)
        layout.addStretch(1)
        return page

    def _stat_card(self, title: str, value: str) -> QFrame:
        card = panel()
        box = QVBoxLayout(card)
        box.setContentsMargins(16, 14, 16, 14)
        label = QLabel(title)
        label.setObjectName("muted")
        value_label = QLabel(value)
        value_label.setStyleSheet("font-size: 21px; font-weight: 750; color: #d5aaff;")
        box.addWidget(label)
        box.addWidget(value_label)
        card.value_label = value_label
        return card

    def _library_page(self) -> QWidget:
        page, layout = self._page("VOD Library", "Manage your local stream recordings. Source files are never moved or deleted.")
        tools = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search titles or file paths…")
        self.search.textChanged.connect(self.refresh_library)
        add = QPushButton("＋  Import videos")
        add.setObjectName("primary")
        add.clicked.connect(self.import_videos)
        remove = QPushButton("Remove from library")
        remove.clicked.connect(self.remove_selected)
        open_file = QPushButton("Open video")
        open_file.clicked.connect(self.open_selected)
        tools.addWidget(self.search, 1)
        tools.addWidget(add)
        tools.addWidget(open_file)
        tools.addWidget(remove)
        layout.addLayout(tools)
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["Title", "Duration", "File size", "Location"])
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        layout.addWidget(self.table, 1)
        self.library_status = QLabel("")
        self.library_status.setObjectName("muted")
        layout.addWidget(self.library_status)
        self.refresh_library()
        return page

    def _hardware_page(self) -> QWidget:
        page, layout = self._page("Hardware", "VODRIFT adapts its workload to the PC it is running on.")
        self.hardware_panel = panel()
        self.hardware_layout = QFormLayout(self.hardware_panel)
        self.hardware_layout.setContentsMargins(20, 20, 20, 20)
        layout.addWidget(self.hardware_panel)
        refresh = QPushButton("Refresh hardware detection")
        refresh.clicked.connect(self.refresh_hardware)
        layout.addWidget(refresh, alignment=Qt.AlignmentFlag.AlignLeft)
        layout.addStretch(1)
        self.refresh_hardware()
        return page

    def _settings_page(self) -> QWidget:
        page, layout = self._page("Settings", "Choose how VODRIFT behaves on this computer.")
        card = panel()
        form = QFormLayout(card)
        form.setContentsMargins(20, 20, 20, 20)
        self.profile_combo = QComboBox()
        self.profile_combo.addItems(["Auto", "Lite", "Balanced", "Performance"])
        self.profile_combo.setCurrentText(self.settings.get("profile", "Auto"))
        self.output_edit = QLineEdit(self.settings.get("output_directory", ""))
        choose = QPushButton("Browse…")
        choose.clicked.connect(self.choose_output)
        output_row = QHBoxLayout()
        output_row.addWidget(self.output_edit, 1)
        output_row.addWidget(choose)
        output_widget = QWidget()
        output_widget.setLayout(output_row)
        form.addRow("Processing profile", self.profile_combo)
        form.addRow("Clip output folder", output_widget)
        save = QPushButton("Save settings")
        save.setObjectName("primary")
        save.clicked.connect(self.save_preferences)
        layout.addWidget(card)
        layout.addWidget(save, alignment=Qt.AlignmentFlag.AlignLeft)
        note = QLabel("Lite uses conservative CPU-first settings. Balanced is the default. Performance is intended for PCs with more memory and a supported GPU.")
        note.setObjectName("muted")
        note.setWordWrap(True)
        layout.addWidget(note)
        layout.addStretch(1)
        return page

    def refresh_overview(self) -> None:
        self.stat_vods.value_label.setText(str(len(self.db.list_vods())))
        self.stat_profile.value_label.setText(self.settings.get("profile", "Auto"))
        self.stat_gpu.value_label.setText("Yes" if self.hardware.get("gpu") else "Not detected")

    def refresh_library(self, *_args) -> None:
        if not hasattr(self, "table"): return
        rows = self.db.list_vods(self.search.text() if hasattr(self, "search") else "")
        self.table.setRowCount(len(rows))
        for row_index, row in enumerate(rows):
            values = [row["title"], self._duration(row.get("duration_seconds")),
                      self._size(row.get("file_size")), row["file_path"]]
            for column, value in enumerate(values):
                cell = QTableWidgetItem(str(value))
                if column == 0: cell.setData(Qt.ItemDataRole.UserRole, row["id"])
                self.table.setItem(row_index, column, cell)
        self.library_status.setText(f"{len(rows)} recording(s) in your library")

    @staticmethod
    def _duration(value) -> str:
        if value is None: return "—"
        seconds = int(value)
        return f"{seconds // 3600:02}:{(seconds % 3600) // 60:02}:{seconds % 60:02}"

    @staticmethod
    def _size(value) -> str:
        if value is None: return "—"
        size = float(value)
        for unit in ("B", "KB", "MB", "GB", "TB"):
            if size < 1024 or unit == "TB": return f"{size:.1f} {unit}"
            size /= 1024
        return "—"

    def import_videos(self) -> None:
        paths, _ = QFileDialog.getOpenFileNames(self, "Import recordings", str(Path.home()), "Video files (" + " ".join("*" + ext for ext in sorted(VIDEO_SUFFIXES)) + ")")
        if not paths: return
        added = 0
        errors = []
        for raw in paths:
            path = Path(raw)
            try:
                duration = probe_duration(path)
                self.db.add_vod(path.stem, path, duration)
                added += 1
            except (OSError, ValueError) as exc:
                errors.append(f"{path.name}: {exc}")
        self.refresh_library()
        self.refresh_overview()
        message = f"Imported or updated {added} recording(s)."
        if errors: message += "\n\n" + "\n".join(errors[:5])
        QMessageBox.information(self, "Import complete", message)

    def _selected_row(self):
        rows = self.table.selectionModel().selectedRows() if hasattr(self, "table") else []
        if not rows: return None
        return rows[0].row()

    def _selected_vod(self):
        row = self._selected_row()
        if row is None: return None
        item = self.table.item(row, 0)
        if not item: return None
        item_id = item.data(Qt.ItemDataRole.UserRole)
        return next((vod for vod in self.db.list_vods() if vod["id"] == item_id), None)

    def remove_selected(self) -> None:
        vod = self._selected_vod()
        if not vod:
            QMessageBox.information(self, "Select a recording", "Choose a VOD from the library first.")
            return
        answer = QMessageBox.question(self, "Remove from library", "Remove this entry from VODRIFT? The original video file will NOT be deleted.")
        if answer == QMessageBox.StandardButton.Yes:
            self.db.remove_vod(vod["id"])
            self.refresh_library()
            self.refresh_overview()

    def open_selected(self) -> None:
        vod = self._selected_vod()
        if not vod:
            QMessageBox.information(self, "Select a recording", "Choose a VOD from the library first.")
            return
        path = Path(vod["file_path"])
        if path.exists(): QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))
        else: QMessageBox.warning(self, "File not found", "This recording has moved or is no longer available.")

    def refresh_hardware(self) -> None:
        self.hardware = detect_hardware()
        if not hasattr(self, "hardware_layout"): return
        while self.hardware_layout.rowCount(): self.hardware_layout.removeRow(0)
        data = [("Operating system", self.hardware.get("os")), ("Processor", self.hardware.get("cpu")),
                ("Logical cores", self.hardware.get("logical_cores")), ("Memory", f'{self.hardware.get("ram_gb")} GB'),
                ("NVIDIA GPU", self.hardware.get("gpu") or "Not detected (CPU mode available)"),
                ("Suggested profile", recommended_profile(self.hardware))]
        for label, value in data: self.hardware_layout.addRow(label, QLabel(str(value)))

    def choose_output(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Choose output folder", self.output_edit.text())
        if folder: self.output_edit.setText(folder)

    def save_preferences(self) -> None:
        self.settings["profile"] = self.profile_combo.currentText()
        self.settings["output_directory"] = self.output_edit.text().strip()
        save_settings(self.settings)
        self.stat_profile.value_label.setText(self.settings["profile"])
        QMessageBox.information(self, "Settings saved", "Your VODRIFT settings have been saved.")

def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("VODRIFT Studio")
    window = MainWindow()
    window.show()
    return app.exec()

if __name__ == "__main__":
    raise SystemExit(main())
