"""VODRIFT Studio — Twitch VOD library and local clipping foundation."""
from __future__ import annotations
import math
import re, sys, webbrowser, threading, json
from dataclasses import asdict
from datetime import date, time, datetime, timedelta
from zoneinfo import ZoneInfo
from pathlib import Path
from urllib.parse import urlencode
from PySide6.QtCore import Qt, QTimer, QUrl, QThread, Signal, QObject
from PySide6.QtGui import QDesktopServices, QFont, QIcon, QPainter, QPen
from PySide6.QtWidgets import (
    QApplication, QFileDialog, QFrame, QHBoxLayout, QLabel, QLineEdit,
    QMainWindow, QMessageBox, QPushButton, QComboBox, QStackedWidget,
    QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget, QHeaderView,
    QFormLayout, QInputDialog, QCheckBox, QPlainTextEdit,
)
from app.config import APP_DIR, load_settings, save_settings
from app.hardware import detect_hardware, recommended_profile
from app.services.database import Database
from app.services.jobs import JobQueue, JobError
from app.services.job_worker import JobWorker
from app.services.folder_watcher import FolderWatcher
from app.services.job_handlers import daily_clip_pipeline_handler, manual_clip_render_handler
from app.services.media import VIDEO_SUFFIXES, probe_duration, validate_clip_range
from app.services.media_setup import media_tools_ready, install_media_tools
from app.services.output_paths import unique_output_path
from app.services.live_capture import RollingCaptureBuffer
from app.services.ffmpeg_capture import FFmpegLiveCapture, LiveCaptureError, export_saved_moment
from app.integrations.obs_websocket import OBSWebSocketClient, OBSWebSocketError
from app.integrations.twitch.auth import TwitchAuth, TwitchError, save_tokens, clear_tokens, load_tokens
from app.integrations.twitch.client import TwitchClient
from app.integrations.twitch.downloader import download_owned_archive, VodDownloadCancelled
from app.integrations.tiktok.auth import (TikTokDesktopOAuth, TikTokOAuthError, save_app_credentials, load_app_credentials, load_token_bundle, clear_tokens as clear_tiktok_tokens)
from app.engine.clipping import render_clip, ClipError, ffmpeg_available
from app.engine.highlights import analyze_audio, analyze_with_speech, save_highlights
from app.publishing.queue import PublishingQueue, QueueError, schedule_two_daily
from app.publishing.exporter import export_approved_clips
from app.publishing.runner import submit_due_approved, reconcile_publishing
from app.editor.vertical import render_vertical_clip, render_layered_vertical_clip, EditError
from app.pipeline import create_daily_clip_batch, PipelineError
from app.services.updater import check_for_update, stage_windows_update, launch_staged_update, UpdateError, CURRENT_VERSION
from app.ui.theme import build_stylesheet, effective_theme_name

ROOT = Path(__file__).resolve().parent.parent

class WaveformBanner(QFrame):
    """Decorative waveform confined to the unused side of the overview banner."""

    def paintEvent(self, event):
        super().paintEvent(event)
        width = min(340, self.width() - 570)
        if width < 80:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        color = self.palette().highlight().color().lighter(230)
        for offset in range(0, width, 6):
            t = offset / width
            envelope = math.sin(math.pi * t) ** 2
            pulse = abs(math.sin(14 * t) * math.cos(37 * t))
            half = int(2 + envelope * (15 + 52 * pulse))
            color.setAlphaF(0.2 + 0.75 * envelope)
            painter.setPen(QPen(color, 3, Qt.SolidLine, Qt.RoundCap))
            x = self.width() - width - 26 + offset
            y = self.height() // 2
            painter.drawLine(x, y - half, x, y + half)
        painter.end()


def panel() -> QFrame:
    frame = QFrame()
    frame.setObjectName("panel")
    return frame

def heading(text: str) -> QLabel:
    label = QLabel(text)
    label.setObjectName("pageTitle")
    return label

class JobSignals(QObject):
    event = Signal(str, object)


class FolderWatcherSignals(QObject):
    scanned = Signal(object)
    error = Signal(str)


class LiveCaptureSignals(QObject):
    error = Signal(str)


class MediaSetupWorker(QThread):
    setup_ready = Signal()
    setup_failed = Signal(str)

    def run(self):
        try:
            install_media_tools()
            self.setup_ready.emit()
        except Exception as exc:
            self.setup_failed.emit(str(exc))


class TwitchDownloadWorker(QThread):
    progress_download = Signal(object)
    result_download = Signal(object)
    failed_download = Signal(str)
    cancelled_download = Signal()

    def __init__(self, client_id, video_id, destination):
        super().__init__()
        self.client_id = client_id
        self.video_id = video_id
        self.destination = destination

    def run(self):
        try:
            result = download_owned_archive(TwitchClient(self.client_id), self.video_id,
                self.destination, on_progress=self.progress_download.emit,
                cancelled=self.isInterruptionRequested)
            self.result_download.emit(result)
        except VodDownloadCancelled:
            self.cancelled_download.emit()
        except Exception as exc:
            self.failed_download.emit(str(exc) if isinstance(exc, TwitchError) else
                "Download could not finish: " + str(exc))


class HighlightWorker(QThread):
    finished_analysis = Signal(object)
    failed_analysis = Signal(str)

    def __init__(self, source: Path, *, use_speech: bool = False):
        super().__init__()
        self.source = source
        self.use_speech = use_speech

    def run(self):
        try:
            if self.use_speech:
                results = analyze_with_speech(self.source, clip_seconds=30, max_results=12)
            else:
                results = [asdict(item) for item in analyze_audio(self.source, clip_seconds=30, max_results=12)]
        except Exception as exc:
            # Optional model loaders and FFmpeg can raise backend-specific errors.
            message = str(exc) or type(exc).__name__
            if self.use_speech:
                message += "\nTo retry with audio alone, disable Whisper speech cues in Settings."
            self.failed_analysis.emit(message)
            return
        self.finished_analysis.emit(results)


class ImportWorker(QThread):
    progress_import = Signal(int, int, str)
    finished_import = Signal(int, object)
    failed_import = Signal(str)

    def __init__(self, database_path: Path, paths: list[Path], folder: Path | None = None):
        super().__init__()
        self.database_path = Path(database_path)
        self.paths = [Path(path) for path in paths]
        self.folder = Path(folder) if folder is not None else None

    def run(self):
        try:
            if self.folder is not None:
                from app.services.importer import discover_videos
                self.paths = discover_videos(self.folder, recursive=True)
            database = Database(self.database_path)
            imported = 0
            errors = []
            total = len(self.paths)
            for index, path in enumerate(self.paths, 1):
                try:
                    database.add_vod(path.stem, path, probe_duration(path))
                    imported += 1
                except (OSError, ValueError) as exc:
                    errors.append(f"{path.name}: {exc}")
                self.progress_import.emit(index, total, path.name)
            self.finished_import.emit(imported, errors)
        except Exception as exc:
            self.failed_import.emit(str(exc))


class TwitchVodWorker(QThread):
    finished_vods = Signal(object)
    failed_vods = Signal(str)

    def __init__(self, client_id: str, *, completed_only=False):
        super().__init__()
        self.client_id = client_id
        self.completed_only = completed_only

    def run(self):
        try:
            client = TwitchClient(self.client_id)
            self.finished_vods.emit(client.get_my_vods(limit=100, completed_only=self.completed_only))
        except Exception as exc:
            self.failed_vods.emit(str(exc))


class PipelineWorker(QThread):
    finished_pipeline = Signal(object)
    failed_pipeline = Signal(str)

    def __init__(self, source: Path, output: Path, queue: PublishingQueue,
                 posting_day: date, timezone: str, first: time, second: time, use_speech: bool = False):
        super().__init__()
        self.source, self.output, self.queue = source, output, queue
        self.posting_day, self.timezone = posting_day, timezone
        self.first, self.second = first, second
        self.use_speech = use_speech

    def run(self):
        try:
            result = create_daily_clip_batch(
                self.source, self.output, self.queue, self.posting_day,
                self.timezone, first_post=self.first, second_post=self.second,
                use_speech=self.use_speech,
            )
            self.finished_pipeline.emit(result)
        except (PipelineError, OSError, ValueError) as exc:
            self.failed_pipeline.emit(str(exc))


class TikTokAuthWorker(QThread):
    authorization_url = Signal(str)
    connected = Signal(object)
    failed = Signal(str)

    def __init__(self, client_key: str, client_secret: str):
        super().__init__()
        self.client_key = client_key
        self.client_secret = client_secret
        self.cancel_event = threading.Event()

    def cancel(self):
        self.cancel_event.set()

    def run(self):
        flow = TikTokDesktopOAuth(self.client_key, "video.publish")
        try:
            url = flow.start()
            self.authorization_url.emit(url)
            tokens = flow.finish(self.client_secret, timeout=240,
                                 cancel_event=self.cancel_event)
            if not self.cancel_event.is_set():
                self.connected.emit(tokens)
        except Exception as exc:
            flow.close()
            if not self.cancel_event.is_set():
                self.failed.emit(str(exc))


class TikTokPublishWorker(QThread):
    """Fetch creator settings or run one approval-gated publishing/reconciliation pass."""
    creator_info_ready = Signal(object)
    cycle_finished = Signal(object)
    failed = Signal(str)

    def __init__(self, queue: PublishingQueue, *, mode: str = "settings",
                 privacy_level: str = ""):
        super().__init__()
        self.queue = queue
        self.mode = mode
        self.privacy_level = privacy_level

    def run(self):
        try:
            from app.integrations.tiktok.client import TikTokClient
            client = TikTokClient()
            creator = client.creator_info()
            self.creator_info_ready.emit(creator)
            if self.mode == "cycle":
                reconciled = reconcile_publishing(self.queue, client)
                submitted = submit_due_approved(self.queue, client, self.privacy_level)
                self.cycle_finished.emit({"reconciled": reconciled, "submitted": submitted})
        except Exception as exc:
            self.failed.emit(str(exc))



class OBSControlWorker(QThread):
    completed = Signal(str, object)
    failed = Signal(str)

    def __init__(self, host: str, port: int, password: str, action: str):
        super().__init__()
        self.host, self.port, self.password, self.action = host, port, password, action

    def run(self):
        try:
            client = OBSWebSocketClient(self.host, self.port, self.password)
            if self.action == "connect":
                version = client.get_version()
                status = client.get_record_status()
                replay = client.request("GetReplayBufferStatus")
                result = {"version": version.get("obsVersion", "unknown"),
                          "recording": bool(status.get("outputActive", False)),
                          "replay_buffer": bool(replay.get("outputActive", False))}
            elif self.action == "start":
                result = client.start_recording()
            elif self.action == "stop":
                result = client.stop_recording()
            elif self.action == "replay":
                result = client.save_replay_buffer()
            else:
                raise OBSWebSocketError("Unknown OBS action.")
            self.completed.emit(self.action, result)
        except Exception as exc:
            self.failed.emit(str(exc))


class MomentExportWorker(QThread):
    exported = Signal(str)
    failed = Signal(str)

    def __init__(self, buffer, moment_id: str, output: Path):
        super().__init__()
        self.buffer, self.moment_id, self.output = buffer, moment_id, output

    def run(self):
        try:
            result = export_saved_moment(self.buffer, self.moment_id, self.output)
            self.exported.emit(str(result))
        except Exception as exc:
            self.failed.emit(str(exc))


class UpdateCheckWorker(QThread):
    """Check the stable release feed without blocking the desktop UI."""
    update_ready = Signal(object)
    failed = Signal(str)

    def run(self):
        try:
            self.update_ready.emit(check_for_update())
        except UpdateError as exc:
            self.failed.emit(str(exc))
        except Exception as exc:
            self.failed.emit(f"Unexpected update-check error: {exc}")


class UpdateStageWorker(QThread):
    """Download and verify a confirmed update without freezing the UI."""
    staged = Signal(object)
    failed = Signal(str)

    def __init__(self, update, parent=None):
        super().__init__(parent)
        self.update = update

    def run(self):
        try:
            self.staged.emit(stage_windows_update(self.update))
        except UpdateError as exc:
            self.failed.emit(str(exc))
        except Exception as exc:
            self.failed.emit(f"Unexpected update-install error: {exc}")


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("VODRIFT Studio")
        self.setMinimumSize(1180, 760)
        icon = ROOT / "assets" / "icons" / "vodrift.svg"
        if icon.exists(): self.setWindowIcon(QIcon(str(icon)))
        self.db = Database()
        self.job_queue = JobQueue(APP_DIR / 'jobs.sqlite3')
        self.recovered_jobs = self.job_queue.recover_interrupted()
        self.publish_queue = PublishingQueue(APP_DIR / 'publishing.sqlite3')
        self.settings = load_settings()
        self.hardware = detect_hardware()
        self.twitch_auth: TwitchAuth | None = None
        self.twitch_vods: list[dict] = []
        self.highlight_worker: HighlightWorker | None = None
        self.twitch_vod_worker: TwitchVodWorker | None = None
        self.twitch_download_worker = None
        self._closing_download = False
        self._download_vod_id = None
        self._automatic_download = False
        self._automatic_fetch = False
        self._auto_attempted_ids = set()
        self._tiktok_creator_snapshot = None
        self.media_setup_worker = None
        media_tools_ready()
        self.import_worker: ImportWorker | None = None
        self._close_after_import = False
        self._close_after_twitch_fetch = False
        self._close_after_tiktok_auth = False
        self._close_after_jobs = False
        self.pipeline_worker = None
        self.tiktok_auth_worker: TikTokAuthWorker | None = None
        self.tiktok_publish_worker: TikTokPublishWorker | None = None
        self.update_worker: UpdateCheckWorker | None = None
        self.update_stage_worker: UpdateStageWorker | None = None
        self.live_capture: FFmpegLiveCapture | None = None
        self.live_capture_buffer: RollingCaptureBuffer | None = None
        self.saved_live_moment_id: str | None = None
        self.moment_export_worker: MomentExportWorker | None = None
        self.obs_worker: OBSControlWorker | None = None
        self._close_after_publish_worker = False
        self.job_signals = JobSignals(self)
        self.job_signals.event.connect(self._on_job_event)
        self.job_worker = JobWorker(
            self.job_queue,
            {
                "daily_clip_pipeline": lambda job, context: daily_clip_pipeline_handler(
                    job, context, self.db, self.publish_queue
                ),
                "manual_clip_render": lambda job, context: manual_clip_render_handler(
                    job, context, self.db
                ),
            },
            on_event=lambda event, payload: self.job_signals.event.emit(event, payload),
        )
        self.stack = QStackedWidget()
        self.nav_buttons: list[QPushButton] = []
        self._build_shell()
        self._build_pages()
        self.refresh_job_table()
        self.folder_watcher_signals = FolderWatcherSignals(self)
        self.folder_watcher_signals.scanned.connect(self._on_watched_folders_scanned)
        self.folder_watcher_signals.error.connect(self._on_watched_folder_error)
        self.folder_watcher: FolderWatcher | None = None
        self._configure_folder_watcher()
        self._apply_theme(self.settings.get("theme", "System"))
        try:
            QApplication.styleHints().colorSchemeChanged.connect(self._on_system_theme_changed)
        except (AttributeError, TypeError):
            pass
        self.auth_timer = QTimer(self)
        self.auth_timer.setInterval(500)
        self.auth_timer.timeout.connect(self._poll_twitch_auth)
        self.job_refresh_timer = QTimer(self)
        self.job_refresh_timer.setInterval(1500)
        self.shutdown_timer = QTimer(self)
        self.shutdown_timer.setInterval(250)
        self.shutdown_timer.timeout.connect(self._finish_close_when_jobs_stop)
        self.job_refresh_timer.timeout.connect(self.refresh_job_table)
        self.publish_timer = QTimer(self)
        self.publish_timer.setInterval(60_000)
        self.publish_timer.timeout.connect(self._tick_auto_publish)
        if bool(self.settings.get("auto_publish_enabled", False)):
            self.publish_timer.start()
        self.show_page(0)
        self.job_worker.start()
        self.job_refresh_timer.start()
        self.twitch_auto_timer = QTimer(self)
        self.twitch_auto_timer.setInterval(300_000)
        self.twitch_auto_timer.timeout.connect(self._tick_auto_twitch)
        self.twitch_auto_timer.start()
        QTimer.singleShot(1000, self._tick_auto_twitch)

    def _apply_theme(self, theme_name: str):
        app = QApplication.instance()
        resolved = effective_theme_name(theme_name, app)
        if app is not None:
            app.setFont(QFont("Segoe UI", 10))
            app.setStyleSheet(build_stylesheet(resolved))
        self._active_theme = resolved

    def _on_system_theme_changed(self, *_):
        if self.settings.get("theme", "System") == "System":
            self._apply_theme("System")

    def _build_shell(self):
        root = QWidget(); root.setObjectName("root")
        outer = QHBoxLayout(root); outer.setContentsMargins(0,0,0,0); outer.setSpacing(0)
        sidebar = QFrame(); sidebar.setObjectName("sidebar"); sidebar.setFixedWidth(218)
        side = QVBoxLayout(sidebar); side.setContentsMargins(20,28,20,22)
        side.setSpacing(7)
        brand = QLabel(); brand.setObjectName("brand")
        wordmark = ROOT / "assets" / "branding" / "vodrift-wordmark.svg"
        if wordmark.exists(): brand.setPixmap(QIcon(str(wordmark)).pixmap(190, 48))
        else: brand.setText("VODRIFT")
        side.addWidget(brand)
        names = ["Overview", "VOD Library", "Twitch", "Clip Studio", "Live Capture",
                 "Hardware", "Publishing", "Settings", "Feedback"]
        for index, name in enumerate(names):
            button = QPushButton(name)
            button.setObjectName("nav")
            button.setCheckable(True)
            button.clicked.connect(lambda checked=False, i=index: self.show_page(i))
            self.nav_buttons.append(button)
        for group, links in (("WORKSPACE", (0, 1, 3, 4)), ("CHANNELS", (2, 6)), ("SYSTEM", (5, 7, 8))):
            if group == "SYSTEM":
                side.addStretch()
            side.addSpacing(16)
            label = QLabel("   " + group)
            label.setObjectName("eyebrow")
            side.addWidget(label)
            for i in links:
                side.addWidget(self.nav_buttons[i])
        outer.addWidget(sidebar); outer.addWidget(self.stack,1)
        self.setCentralWidget(root)

    def _build_pages(self):
        self.stack.addWidget(self._overview_page())
        self.stack.addWidget(self._library_page())
        self.stack.addWidget(self._twitch_page())
        self.stack.addWidget(self._clips_page())
        self.stack.addWidget(self._live_capture_page())
        self.stack.addWidget(self._hardware_page())
        self.stack.addWidget(self._publishing_page())
        self.stack.addWidget(self._settings_page())
        self.stack.addWidget(self._feedback_page())

    def _feedback_page(self):
        page, layout = self._page("Feedback", "Report a problem or suggest a change to VODRIFT.")
        card = panel()
        box = QVBoxLayout(card)
        box.setContentsMargins(24, 22, 24, 22)
        box.setSpacing(12)
        self.feedback_kind = QComboBox()
        self.feedback_kind.addItems(["Bug report", "Feature request", "General feedback"])
        self.feedback_title = QLineEdit()
        self.feedback_title.setPlaceholderText("Summarize your feedback")
        self.feedback_title.setMaxLength(120)
        self.feedback_details = QPlainTextEdit()
        self.feedback_details.setPlaceholderText("What happened? What would you like to see instead?")
        self.feedback_details.setMinimumHeight(145)
        for name, field in (("Category", self.feedback_kind), ("Title", self.feedback_title),
                            ("Details", self.feedback_details)):
            label = QLabel(name)
            label.setBuddy(field)
            box.addWidget(label)
            box.addWidget(field)
        notice = QLabel("Review opens your draft on GitHub. Posted issues are public. Leave out private information and access tokens.")
        notice.setWordWrap(True)
        notice.setObjectName("muted")
        box.addWidget(notice)
        actions = QHBoxLayout()
        review = QPushButton("Review on GitHub")
        review.setObjectName("primary")
        review.clicked.connect(lambda: self._share_feedback(True))
        copy = QPushButton("Copy feedback")
        copy.clicked.connect(lambda: self._share_feedback(False))
        actions.addWidget(review)
        actions.addWidget(copy)
        actions.addStretch()
        box.addLayout(actions)
        self.feedback_status = QLabel()
        self.feedback_status.setWordWrap(True)
        box.addWidget(self.feedback_status)
        layout.addWidget(card)
        return page

    def _share_feedback(self, review):
        title = self.feedback_title.text().strip()
        details = self.feedback_details.toPlainText().strip()
        if not title or not details:
            self.feedback_status.setText("Enter a title and details to continue.")
            (self.feedback_title if not title else self.feedback_details).setFocus()
            return
        subject = f"[{self.feedback_kind.currentText()}] {title}"
        if not review:
            QApplication.clipboard().setText(f"{subject}\n\n{details}")
            self.feedback_status.setText("Copied to clipboard.")
            return
        url = "https://github.com/IGN1TE/VODRIFT/issues/new?" + urlencode(
            {"title": subject, "body": details})
        if len(url) > 2000:
            self.feedback_status.setText("Draft too long for a link. Copy feedback and paste it into a new GitHub issue.")
        elif QDesktopServices.openUrl(QUrl.fromEncoded(url.encode("ascii"))):
            self.feedback_status.setText("Finish reviewing and posting in your browser.")
        else:
            self.feedback_status.setText("Browser unavailable. Use Copy feedback to keep your draft.")


    def show_page(self,index):
        self.stack.setCurrentIndex(index)
        for i, button in enumerate(self.nav_buttons): button.setChecked(i==index)
        if index==0: self.refresh_overview()
        elif index==1: self.refresh_library()
        elif index==2: self.refresh_twitch_status()
        elif index==5: self.refresh_hardware()
        elif index==3: self.refresh_clip_library()
        elif index==6: self.refresh_publish_queue()

    def _page(self,title,subtitle=""):
        page=QWidget(); layout=QVBoxLayout(page); layout.setContentsMargins(34,28,34,26); layout.setSpacing(16)
        layout.addWidget(heading(title))
        if subtitle:
            sub=QLabel(subtitle); sub.setObjectName("muted"); sub.setWordWrap(True); layout.addWidget(sub)
        return page,layout

    def _stat_card(self,title,value):
        card=panel(); card.setProperty("designRole", "stat"); box=QVBoxLayout(card); box.setContentsMargins(18,16,18,16)
        label=QLabel(title); label.setObjectName("statLabel")
        val=QLabel(value); val.setObjectName("statValue")
        box.addWidget(label); box.addWidget(val); card.value_label=val
        return card

    def _overview_page(self):
        page,layout=self._page("Overview")
        cards=QHBoxLayout()
        self.stat_vods=self._stat_card("VODs in library","0")
        self.stat_profile=self._stat_card("Processing profile",self.settings.get("profile","Auto"))
        self.stat_gpu=self._stat_card("GPU detected","Checking…")
        self.stat_twitch=self._stat_card("Twitch","Not connected")
        for card in (self.stat_vods,self.stat_profile,self.stat_gpu,self.stat_twitch): cards.addWidget(card)
        cards.setSpacing(14)
        hero=WaveformBanner(); hero.setObjectName("panel"); hero.setProperty("designRole", "hero"); box=QVBoxLayout(hero); box.setContentsMargins(28,26,28,26)
        kicker = QLabel("CLIP STUDIO")
        kicker.setObjectName("eyebrow")
        self.hero_title = QLabel("Start with a recording")
        self.hero_title.setObjectName("heroTitle")
        copy = QLabel("Find highlights and cut clips while keeping your original video intact.")
        copy.setObjectName("muted")
        copy.setWordWrap(True)
        row = QHBoxLayout()
        imp = QPushButton("+  Import videos")
        imp.setObjectName("primary")
        imp.clicked.connect(self.import_videos)
        library = QPushButton("Browse library")
        library.clicked.connect(lambda: self.show_page(1))
        studio = QPushButton("Open Clip Studio")
        studio.clicked.connect(lambda: self.show_page(3))
        for button in (imp, library, studio):
            row.addWidget(button)
        row.addStretch()
        box.addWidget(kicker)
        box.addWidget(self.hero_title)
        box.addWidget(copy)
        box.addSpacing(12)
        box.addLayout(row)
        layout.addWidget(hero)
        layout.addLayout(cards)
        jobs_panel = panel()
        jobs_panel.setProperty("designRole", "card")
        jobs_box = QVBoxLayout(jobs_panel)
        jobs_box.setContentsMargins(16, 14, 16, 14)
        jobs_title = QLabel("Background jobs")
        jobs_title.setObjectName("sectionTitle")
        jobs_box.addWidget(jobs_title)
        self.job_table = QTableWidget(0, 6)
        self.job_table.setHorizontalHeaderLabels(["ID", "Task", "Status", "Progress", "Details", "Checkpoint"])
        self.job_table.setShowGrid(False)
        self.job_table.verticalHeader().setVisible(False)
        self.job_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.job_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        for col in (0, 2, 3): self.job_table.horizontalHeader().setSectionResizeMode(col, QHeaderView.ResizeMode.ResizeToContents)
        self.job_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.job_table.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        self.job_table.horizontalHeader().setSectionResizeMode(5, QHeaderView.ResizeMode.ResizeToContents)
        self.job_table.setMaximumHeight(190)
        jobs_box.addWidget(self.job_table)
        self.jobs_empty = QLabel("No jobs in progress")
        self.jobs_empty.setAlignment(Qt.AlignCenter)
        self.jobs_empty.setMinimumHeight(72)
        jobs_box.addWidget(self.jobs_empty)
        self.job_controls = QWidget()
        job_actions = QHBoxLayout(self.job_controls)
        job_actions.setContentsMargins(0, 0, 0, 0)
        pause_job = QPushButton("Pause queued"); pause_job.clicked.connect(self.pause_selected_job)
        resume_job = QPushButton("Resume"); resume_job.clicked.connect(self.resume_selected_job)
        cancel_job = QPushButton("Cancel"); cancel_job.clicked.connect(self.cancel_selected_job)
        retry_job = QPushButton("Retry failed"); retry_job.clicked.connect(self.retry_selected_job)
        refresh_jobs = QPushButton("Refresh"); refresh_jobs.clicked.connect(self.refresh_job_table)
        for button in (pause_job, resume_job, cancel_job, retry_job, refresh_jobs): job_actions.addWidget(button)
        job_actions.addStretch(1)
        jobs_box.addWidget(self.job_controls)
        self.job_status = QLabel("Jobs run locally. Running renders finish or recover after restart.")
        self.job_status.setObjectName("muted")
        jobs_box.addWidget(self.job_status)
        layout.addWidget(jobs_panel)
        self.refresh_job_table()
        layout.addStretch(1)
        return page

    def _library_page(self):
        page, layout = self._page(
            "VOD Library",
            "Select a recording to find highlights or create a clip. Double-click to open the source."
        )
        toolbar = panel()
        toolbar.setProperty("designRole", "card")
        tools = QHBoxLayout(toolbar)
        tools.setContentsMargins(16, 13, 16, 13)
        self.search = QLineEdit()
        self.search.setClearButtonEnabled(True)
        self.search.setPlaceholderText("Search recordings by title or file path…")
        self.search.textChanged.connect(self.refresh_library)
        self.import_button = QPushButton("+  Import videos")
        self.import_button.setObjectName("primary")
        self.import_button.clicked.connect(self.import_videos)
        self.import_folder_button = QPushButton("Import folder")
        self.import_folder_button.clicked.connect(self.import_folder)
        tools.addWidget(self.search, 1)
        tools.addWidget(self.import_button)
        tools.addWidget(self.import_folder_button)
        layout.addWidget(toolbar)

        self.library_actions = QWidget()
        actions = QHBoxLayout(self.library_actions)
        actions.setContentsMargins(0, 0, 0, 0)
        history = QPushButton("History")
        history.clicked.connect(self.show_processing_history)
        open_btn = QPushButton("Open source")
        open_btn.clicked.connect(self.open_selected)
        self.download_action_button = QPushButton("Get Twitch VOD")
        self.download_action_button.clicked.connect(self._get_twitch_recording)
        self.clip_action_button = QPushButton("Create clip")
        self.clip_action_button.setObjectName("primary")
        self.clip_action_button.clicked.connect(self.create_clip_from_selection)
        self.vertical_action_button = QPushButton("Vertical clip")
        self.vertical_action_button.clicked.connect(self.create_vertical_clip_from_selection)
        analyze = QPushButton("Find highlights")
        analyze.clicked.connect(self.analyze_selected_vod)
        batch = QPushButton("Daily batch")
        batch.clicked.connect(self.create_daily_batch_selected)
        remove = QPushButton("Remove entry")
        remove.clicked.connect(self.remove_selected)
        for button in (self.clip_action_button, self.vertical_action_button, analyze, batch, open_btn, history, remove):
            actions.addWidget(button)
        actions.addStretch(1)
        tools.addWidget(self.download_action_button)
        self.cancel_download_button = QPushButton("Cancel download")
        self.cancel_download_button.setVisible(False)
        self.cancel_download_button.clicked.connect(self._cancel_twitch_download)
        tools.addWidget(self.cancel_download_button)
        layout.addWidget(self.library_actions)

        library_card = panel()
        library_card.setProperty("designRole", "card")
        library_box = QVBoxLayout(library_card)
        library_box.setContentsMargins(14, 12, 14, 12)
        self.library_summary = QLabel("Your media library")
        self.library_summary.setObjectName("sectionTitle")
        library_box.addWidget(self.library_summary)
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["Recording", "Source", "Duration", "Size", "File location"])
        self.table.setShowGrid(False)
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().setDefaultSectionSize(42)
        for col in range(4):
            self.table.horizontalHeader().setSectionResizeMode(col, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        self.table.doubleClicked.connect(self.open_selected)
        self.table.itemSelectionChanged.connect(self._sync_library_actions)
        self.table.horizontalHeader().setMaximumSectionSize(320)
        library_box.addWidget(self.table, 1)
        self.library_empty = QLabel()
        self.library_empty.setAlignment(Qt.AlignCenter)
        self.library_empty.setObjectName("sectionTitle")
        library_box.addWidget(self.library_empty, 1)
        self.library_status = QLabel("")
        self.library_status.setObjectName("muted")
        library_box.addWidget(self.library_status)
        layout.addWidget(library_card, 1)
        self.refresh_library()
        return page

    def _twitch_page(self):
        page,layout=self._page("Twitch","Connect your broadcaster account and discover your archived VODs.")
        card=panel(); form=QFormLayout(card); form.setContentsMargins(18,16,18,16)
        self.twitch_client_id=QLineEdit(self.settings.get("twitch_client_id",""))
        self.twitch_client_id.setPlaceholderText("Twitch Developer Client ID")
        self.twitch_client_id_label=QLabel("Client ID")
        self.twitch_client_id_preconfigured=bool(self.twitch_client_id.text().strip())
        self.twitch_client_id.setVisible(not self.twitch_client_id_preconfigured)
        self.twitch_client_id_label.setVisible(not self.twitch_client_id_preconfigured)
        form.addRow(self.twitch_client_id_label,self.twitch_client_id)
        actions=QHBoxLayout()
        self.twitch_connect=QPushButton("Connect Twitch"); self.twitch_connect.setObjectName("primary"); self.twitch_connect.clicked.connect(self.connect_twitch)
        self.twitch_disconnect=QPushButton("Disconnect"); self.twitch_disconnect.clicked.connect(self.disconnect_twitch)
        self.twitch_refresh=QPushButton("Refresh VODs"); self.twitch_refresh.clicked.connect(self.fetch_twitch_vods)
        actions.addWidget(self.twitch_connect); actions.addWidget(self.twitch_disconnect); actions.addWidget(self.twitch_refresh); actions.addStretch(1)
        layout.addWidget(card); layout.addLayout(actions)
        self.auto_twitch_checkbox = QCheckBox("Automatically download the newest completed public archive and prepare two clips (beta)")
        self.auto_twitch_checkbox.setChecked(bool(self.settings.get("auto_twitch_enabled", False)))
        self.auto_twitch_checkbox.toggled.connect(self._toggle_auto_twitch)
        layout.addWidget(self.auto_twitch_checkbox)
        self.media_setup_button = QPushButton('Install FFmpeg / FFprobe' if not media_tools_ready() else 'Media tools ready')
        self.media_setup_button.setEnabled(not media_tools_ready())
        self.media_setup_button.clicked.connect(self._start_media_setup)
        layout.addWidget(self.media_setup_button)
        self.twitch_status=QLabel("Not connected"); self.twitch_status.setObjectName("muted"); layout.addWidget(self.twitch_status)
        self.twitch_table=QTableWidget(0,4); self.twitch_table.setHorizontalHeaderLabels(["Title","Created","Duration","Views"])
        self.twitch_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.twitch_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.twitch_table.horizontalHeader().setSectionResizeMode(0,QHeaderView.ResizeMode.Stretch)
        for col in (1,2,3): self.twitch_table.horizontalHeader().setSectionResizeMode(col,QHeaderView.ResizeMode.ResizeToContents)
        layout.addWidget(self.twitch_table,1)
        bottom=QHBoxLayout()
        add=QPushButton("Add selected VODs to library"); add.setObjectName("primary"); add.clicked.connect(self.add_selected_twitch_vods)
        open_btn=QPushButton("Open selected on Twitch"); open_btn.clicked.connect(self.open_selected_twitch)
        bottom.addWidget(add); bottom.addWidget(open_btn); bottom.addStretch(1); layout.addLayout(bottom)
        hint_text=("VODRIFT is preconfigured for Twitch. Choose Connect Twitch and authorize your own account in the browser." if self.twitch_client_id_preconfigured else "Development setup: create a Twitch Developer app as a Public client, add http://localhost:17563 as its OAuth redirect URL, then paste its Client ID above. VODRIFT uses PKCE and your operating system credential store.")
        hint=QLabel(hint_text)
        hint.setObjectName("muted"); hint.setWordWrap(True); layout.addWidget(hint)
        self.refresh_twitch_status(); return page

    def _clips_page(self):
        page, layout = self._page(
            "Clip Studio",
            "Turn long-form recordings into polished clips. Choose a source, then create a standard or vertical edit."
        )
        top = QHBoxLayout()
        source_card = panel()
        source_card.setProperty("designRole", "card")
        source_box = QVBoxLayout(source_card)
        source_box.setContentsMargins(16, 14, 16, 14)
        source_title = QLabel("SOURCE LIBRARY")
        source_title.setObjectName("eyebrow")
        source_box.addWidget(source_title)
        self.clip_source_table = QTableWidget(0, 3)
        self.clip_source_table.setHorizontalHeaderLabels(["Recording", "Duration", "Type"])
        self.clip_source_table.setShowGrid(False)
        self.clip_source_table.verticalHeader().setVisible(False)
        self.clip_source_table.verticalHeader().setDefaultSectionSize(40)
        self.clip_source_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.clip_source_table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.clip_source_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.clip_source_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.clip_source_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.clip_source_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.clip_source_table.currentCellChanged.connect(self._clip_source_changed)
        source_box.addWidget(self.clip_source_table, 1)
        self.sources_empty = QLabel("Import a recording to start editing.")
        self.sources_empty.setAlignment(Qt.AlignCenter)
        source_box.addWidget(self.sources_empty, 1)
        source_actions = QHBoxLayout()
        import_source = QPushButton("+ Import recording")
        import_source.setObjectName("primary")
        import_source.clicked.connect(self.import_videos)
        open_library = QPushButton("Manage library")
        open_library.clicked.connect(lambda: self.show_page(1))
        source_actions.addWidget(import_source)
        source_actions.addWidget(open_library)
        source_actions.addStretch(1)
        source_box.addLayout(source_actions)
        top.addWidget(source_card, 5)

        editor_card = panel()
        editor_card.setProperty("designRole", "hero")
        editor = QVBoxLayout(editor_card)
        editor.setContentsMargins(22, 20, 22, 20)
        editor_kicker = QLabel("EDIT WORKSPACE")
        editor_kicker.setObjectName("eyebrow")
        editor.addWidget(editor_kicker)
        self.clip_source_title = QLabel("Choose a recording")
        self.clip_source_title.setObjectName("heroTitle")
        self.clip_source_title.setWordWrap(True)
        self.clip_source_meta = QLabel("Select a local video from your source library to get started.")
        self.clip_source_meta.setObjectName("muted")
        self.clip_source_meta.setWordWrap(True)
        editor.addWidget(self.clip_source_title)
        editor.addWidget(self.clip_source_meta)
        editor.addSpacing(12)
        preview = QFrame()
        preview.setObjectName("previewSurface")
        preview_layout = QVBoxLayout(preview)
        preview_layout.setContentsMargins(14, 18, 14, 18)
        preview_label = QLabel("CLIP FORMATS")
        preview_label.setObjectName("previewMark")
        preview_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        preview_layout.addStretch(1)
        preview_layout.addWidget(preview_label)
        preview_hint = QLabel("Standard keeps the original frame. Vertical crops to 9:16.")
        preview_hint.setObjectName("muted")
        preview_hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        preview_hint.setWordWrap(True)
        preview_layout.addWidget(preview_hint)
        preview_layout.addStretch(1)
        editor.addWidget(preview, 1)
        self.ffmpeg_label = QLabel("FFmpeg ready" if ffmpeg_available() else "FFmpeg not found — install it and add it to PATH.")
        self.ffmpeg_label.setObjectName("statusReady" if ffmpeg_available() else "statusWarning")
        editor.addWidget(self.ffmpeg_label)
        self.clip_open_source_button = QPushButton("Open source video")
        self.clip_open_source_button.clicked.connect(self._open_clip_source)
        self.clip_open_source_button.setEnabled(False)
        self.clip_create_button = QPushButton("Create standard clip")
        self.clip_create_button.setObjectName("primary")
        self.clip_create_button.clicked.connect(self.create_clip_from_selection)
        self.clip_vertical_button = QPushButton("Vertical clip")
        self.clip_vertical_button.clicked.connect(self.create_vertical_clip_from_selection)
        editor.addWidget(self.clip_open_source_button)
        editor.addWidget(self.clip_create_button)
        editor.addWidget(self.clip_vertical_button)
        top.addWidget(editor_card, 4)
        layout.addLayout(top, 3)

        exports_card = panel()
        exports_card.setProperty("designRole", "card")
        exports_box = QVBoxLayout(exports_card)
        exports_box.setContentsMargins(14, 12, 14, 12)
        exports_title = QLabel("RECENT EXPORTS")
        exports_title.setObjectName("eyebrow")
        exports_box.addWidget(exports_title)
        self.clip_table = QTableWidget(0, 3)
        self.clip_table.setHorizontalHeaderLabels(["Export", "File size", "Saved location"])
        self.clip_table.setShowGrid(False)
        self.clip_table.verticalHeader().setVisible(False)
        self.clip_table.verticalHeader().setDefaultSectionSize(38)
        self.clip_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.clip_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.clip_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.clip_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        exports_box.addWidget(self.clip_table)
        self.exports_empty = QLabel("Finished clips will appear here.")
        self.exports_empty.setAlignment(Qt.AlignCenter)
        self.exports_empty.setObjectName("muted")
        exports_box.addWidget(self.exports_empty, 1)
        layout.addWidget(exports_card, 2)
        self._refresh_clip_sources()
        self.refresh_clip_library()
        return page

    def _live_capture_page(self):
        page, layout = self._page(
            "Live Capture",
            "Keep a rolling local buffer while you stream. Save the last moments without recording the whole session."
        )
        obs_card = panel()
        obs_form = QFormLayout(obs_card)
        obs_form.setContentsMargins(20, 18, 20, 18)
        self.obs_host_edit = QLineEdit(self.settings.get("obs_host", "127.0.0.1"))
        self.obs_port_edit = QLineEdit(str(self.settings.get("obs_port", 4455)))
        self.obs_password_edit = QLineEdit()
        self.obs_password_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.obs_password_edit.setPlaceholderText("OBS WebSocket password (not saved)")
        obs_form.addRow("OBS host", self.obs_host_edit)
        obs_form.addRow("WebSocket port", self.obs_port_edit)
        obs_form.addRow("Password", self.obs_password_edit)
        obs_actions = QHBoxLayout()
        self.obs_connect_button = QPushButton("Connect to OBS")
        self.obs_connect_button.setObjectName("primary")
        self.obs_connect_button.clicked.connect(lambda: self.run_obs_action("connect"))
        self.obs_start_button = QPushButton("Start recording")
        self.obs_start_button.clicked.connect(lambda: self.run_obs_action("start"))
        self.obs_stop_button = QPushButton("Stop recording")
        self.obs_stop_button.clicked.connect(lambda: self.run_obs_action("stop"))
        self.obs_replay_button = QPushButton("Save OBS replay buffer")
        self.obs_replay_button.clicked.connect(lambda: self.run_obs_action("replay"))
        for button in (self.obs_connect_button, self.obs_start_button, self.obs_stop_button, self.obs_replay_button):
            obs_actions.addWidget(button)
        obs_actions.addStretch(1)
        obs_form.addRow(obs_actions)
        self.obs_status = QLabel("OBS is not connected. Enable WebSocket Server in OBS → Tools → WebSocket Server Settings.")
        self.obs_status.setObjectName("muted")
        self.obs_status.setWordWrap(True)
        obs_form.addRow("OBS status", self.obs_status)
        layout.addWidget(obs_card)

        card = panel()
        form = QFormLayout(card)
        form.setContentsMargins(20, 18, 20, 18)
        self.live_capture_signals = LiveCaptureSignals(self)
        self.live_capture_signals.error.connect(lambda message: self.statusBar().showMessage("Live capture: " + message, 15000))
        self.capture_source_edit = QLineEdit(self.settings.get("live_capture_source", ""))
        self.capture_source_edit.setPlaceholderText("rtmp://127.0.0.1:1935/live/stream")
        form.addRow("Input URL or file", self.capture_source_edit)
        hint = QLabel(
            "Connect an FFmpeg-readable source. For OBS, send a local/custom RTMP output to an endpoint "
            "you control, then paste that stream URL here. A local media file can also be used to test. "
            "VODRIFT does not start or reconfigure OBS for you."
        )
        hint.setObjectName("muted")
        hint.setWordWrap(True)
        form.addRow(hint)
        actions = QHBoxLayout()
        self.capture_start_button = QPushButton("Start rolling capture")
        self.capture_start_button.setObjectName("primary")
        self.capture_start_button.clicked.connect(self.start_live_capture)
        self.capture_stop_button = QPushButton("Stop capture")
        self.capture_stop_button.setEnabled(False)
        self.capture_stop_button.clicked.connect(self.stop_live_capture)
        self.capture_save_button = QPushButton("Save last 30 seconds")
        self.capture_save_button.setEnabled(False)
        self.capture_save_button.clicked.connect(self.save_live_moment)
        actions.addWidget(self.capture_start_button)
        actions.addWidget(self.capture_stop_button)
        actions.addWidget(self.capture_save_button)
        actions.addStretch(1)
        form.addRow(actions)
        self.capture_status = QLabel("Stopped. Local rolling buffer limit: 2 GB / 15 minutes.")
        self.capture_status.setObjectName("muted")
        form.addRow("Status", self.capture_status)
        layout.addWidget(card)
        export_row = QHBoxLayout()
        self.capture_export_button = QPushButton("Export saved moment to MP4")
        self.capture_export_button.setEnabled(False)
        self.capture_export_button.clicked.connect(self.export_live_moment)
        export_row.addWidget(self.capture_export_button)
        export_row.addStretch(1)
        layout.addLayout(export_row)
        layout.addStretch(1)
        return page

    def run_obs_action(self, action: str):
        if self.obs_worker and self.obs_worker.isRunning():
            return
        try:
            host = self.obs_host_edit.text().strip()
            port = int(self.obs_port_edit.text().strip())
            password = self.obs_password_edit.text()
            if not host or not 1 <= port <= 65535:
                raise ValueError("Enter a valid OBS host and port.")
            self.settings["obs_host"] = host
            self.settings["obs_port"] = port
            save_settings(self.settings)
        except ValueError as exc:
            QMessageBox.information(self, "OBS settings", str(exc))
            return
        self.obs_status.setText("Connecting to OBS…" if action == "connect" else "Sending request to OBS…")
        for button in (self.obs_connect_button, self.obs_start_button, self.obs_stop_button, self.obs_replay_button):
            button.setEnabled(False)
        self.obs_worker = OBSControlWorker(host, port, password, action)
        self.obs_worker.completed.connect(self._obs_action_completed)
        self.obs_worker.failed.connect(self._obs_action_failed)
        self.obs_worker.finished.connect(self._obs_worker_finished)
        self.obs_worker.start()

    def _obs_action_completed(self, action: str, result: dict):
        if action == "connect":
            self.obs_status.setText(
                f"Connected to OBS {result.get('version', 'unknown')}. "
                f"Recording: {'active' if result.get('recording') else 'stopped'}; "
                f"replay buffer: {'enabled' if result.get('replay_buffer') else 'disabled'}."
            )
        elif action == "start":
            self.obs_status.setText("OBS recording started.")
        elif action == "stop":
            self.obs_status.setText("OBS recording stopped. VODRIFT will import the finalized file from a watched folder.")
        elif action == "replay":
            self.obs_status.setText("OBS accepted the replay-buffer save request. The clip is written to OBS's configured recording path.")
            QMessageBox.information(
                self, "Replay buffer saved",
                "OBS accepted the save request. The replay file is written to OBS's configured recording path. "
                "Add that folder to VODRIFT Settings → Watched folders to import it automatically."
            )

    def _obs_action_failed(self, message: str):
        self.obs_status.setText("OBS request failed. Check the host, port, password and OBS WebSocket settings.")
        QMessageBox.warning(self, "OBS connection/action failed", message)

    def _obs_worker_finished(self):
        for button in (self.obs_connect_button, self.obs_start_button, self.obs_stop_button, self.obs_replay_button):
            button.setEnabled(True)

    def start_live_capture(self):
        source = self.capture_source_edit.text().strip()
        if not source:
            QMessageBox.information(self, "Capture source required", "Enter an FFmpeg-readable stream URL or local media file.")
            return
        if self.live_capture and self.live_capture.running:
            return
        try:
            self.settings["live_capture_source"] = source
            save_settings(self.settings)
            self.live_capture_buffer = RollingCaptureBuffer(
                APP_DIR / "live_capture",
                max_duration_seconds=900,
                max_bytes=2 * 1024 * 1024 * 1024,
            )
            self.live_capture = FFmpegLiveCapture(
                self.live_capture_buffer, ["-i", source], segment_seconds=5,
                on_error=lambda message: self.live_capture_signals.error.emit(message),
            )
            self.live_capture.start()
            self.saved_live_moment_id = None
            self.capture_start_button.setEnabled(False)
            self.capture_stop_button.setEnabled(True)
            self.capture_save_button.setEnabled(True)
            self.capture_export_button.setEnabled(False)
            self.capture_status.setText("Capturing. Save a moment at any time; only finalized segments are included.")
        except (LiveCaptureError, OSError, ValueError) as exc:
            self.live_capture = None
            self.capture_status.setText("Capture could not start.")
            QMessageBox.warning(self, "Live capture failed", str(exc))

    def stop_live_capture(self):
        if self.live_capture:
            try:
                self.live_capture.stop()
            except LiveCaptureError as exc:
                QMessageBox.warning(self, "Capture stop issue", str(exc))
        self.capture_start_button.setEnabled(True)
        self.capture_stop_button.setEnabled(False)
        self.capture_save_button.setEnabled(False)
        self.capture_status.setText("Capture stopped. Saved moments remain available for export.")

    def save_live_moment(self):
        if not self.live_capture or not self.live_capture.running:
            QMessageBox.information(self, "Capture is not running", "Start capture before saving a moment.")
            return
        try:
            moment = self.live_capture.save_recent_moment(30, "Live moment")
            self.saved_live_moment_id = moment.moment_id
            self.capture_export_button.setEnabled(True)
            self.capture_status.setText("Saved moment: %.1fs–%.1fs. Export it when ready." % (moment.start_time, moment.end_time))
        except (LiveCaptureError, ValueError) as exc:
            QMessageBox.information(self, "Moment not ready yet", str(exc))

    def export_live_moment(self):
        if not self.live_capture_buffer or not self.saved_live_moment_id:
            return
        if self.moment_export_worker and self.moment_export_worker.isRunning():
            return
        folder = Path(self.settings.get("output_directory", str(Path.home() / "Videos" / "VODRIFT")))
        destination = unique_output_path(folder / "live_moment.mp4")
        self.capture_export_button.setEnabled(False)
        self.capture_status.setText("Exporting saved moment to MP4…")
        self.moment_export_worker = MomentExportWorker(self.live_capture_buffer, self.saved_live_moment_id, destination)
        self.moment_export_worker.exported.connect(self._live_moment_exported)
        self.moment_export_worker.failed.connect(self._live_moment_export_failed)
        self.moment_export_worker.finished.connect(lambda: self.capture_export_button.setEnabled(bool(self.saved_live_moment_id)))
        self.moment_export_worker.start()

    def _live_moment_exported(self, output):
        path = Path(output)
        try:
            self.db.add_vod(path.stem, path, probe_duration(path))
            self.refresh_library()
        except (OSError, ValueError):
            pass
        self.refresh_clip_library()
        self.capture_status.setText("Moment exported and added to your VOD Library: " + str(path))
        QMessageBox.information(self, "Moment exported", "Saved your live moment:\\n" + str(path))

    def _live_moment_export_failed(self, message):
        self.capture_status.setText("Moment export failed.")
        QMessageBox.warning(self, "Moment export failed", message)

    def _publishing_page(self):
        page, layout = self._page(
            "Publishing",
            "Keep every post organized. Review clips, approve the ones you want, and export ready-to-upload videos."
        )
        account = panel()
        account.setProperty("designRole", "card")
        account_layout = QVBoxLayout(account)
        account_layout.setContentsMargins(18, 16, 18, 16)
        account_heading = QLabel("ACCOUNT & DELIVERY")
        account_heading.setObjectName("eyebrow")
        account_layout.addWidget(account_heading)
        self.tiktok_account_status = QLabel(
            "No TikTok connection needed. Export approved clips and upload them manually in TikTok."
        )
        self.tiktok_account_status.setObjectName("muted")
        self.tiktok_account_status.setWordWrap(True)
        account_layout.addWidget(self.tiktok_account_status)
        self.tiktok_advanced_toggle = QCheckBox("Show optional TikTok API connection (advanced)")
        account_layout.addWidget(self.tiktok_advanced_toggle)
        self.tiktok_api_panel = QWidget()
        api_form = QFormLayout(self.tiktok_api_panel)
        saved_key, saved_secret = load_app_credentials()
        self.tiktok_client_key = QLineEdit(saved_key or "")
        self.tiktok_client_key.setPlaceholderText("VODRIFT app Client Key")
        self.tiktok_client_secret = QLineEdit()
        self.tiktok_client_secret.setEchoMode(QLineEdit.EchoMode.Password)
        self.tiktok_client_secret.setPlaceholderText("VODRIFT app Client Secret")
        api_form.addRow("API Client Key", self.tiktok_client_key)
        api_form.addRow("API Client Secret", self.tiktok_client_secret)
        account_actions = QHBoxLayout()
        self.tiktok_connect_button = QPushButton("Connect TikTok API")
        self.tiktok_connect_button.setObjectName("primary")
        self.tiktok_connect_button.clicked.connect(self.connect_tiktok)
        self.tiktok_disconnect_button = QPushButton("Disconnect API")
        self.tiktok_disconnect_button.clicked.connect(self.disconnect_tiktok)
        account_actions.addWidget(self.tiktok_connect_button)
        account_actions.addWidget(self.tiktok_disconnect_button)
        account_actions.addStretch(1)
        api_form.addRow(account_actions)
        account_layout.addWidget(self.tiktok_api_panel)
        self.tiktok_api_panel.setVisible(False)
        self.tiktok_advanced_toggle.toggled.connect(self.tiktok_api_panel.setVisible)
        layout.addWidget(account)

        schedule = panel()
        schedule.setProperty("designRole", "card")
        schedule_layout = QVBoxLayout(schedule)
        schedule_layout.setContentsMargins(18, 14, 18, 14)
        schedule_title = QLabel("POSTING SCHEDULE")
        schedule_title.setObjectName("eyebrow")
        schedule_layout.addWidget(schedule_title)
        form = QFormLayout()
        self.post_timezone = QLineEdit(self.settings.get("posting_timezone", "UTC"))
        self.post_first = QLineEdit(self.settings.get("posting_time_1", "12:00"))
        self.post_second = QLineEdit(self.settings.get("posting_time_2", "18:00"))
        form.addRow("Timezone (IANA)", self.post_timezone)
        form.addRow("First daily post (HH:MM)", self.post_first)
        form.addRow("Second daily post (HH:MM)", self.post_second)
        schedule_layout.addLayout(form)
        layout.addWidget(schedule)

        queue_card = panel()
        queue_card.setProperty("designRole", "card")
        queue_layout = QVBoxLayout(queue_card)
        queue_layout.setContentsMargins(14, 12, 14, 12)
        queue_title = QLabel("PUBLISHING QUEUE")
        queue_title.setObjectName("eyebrow")
        queue_layout.addWidget(queue_title)
        actions = QHBoxLayout()
        add = QPushButton("+ Queue two vertical clips")
        add.setObjectName("primary")
        add.clicked.connect(self.queue_two_clips)
        approve = QPushButton("Approve selected")
        approve.clicked.connect(self.approve_queue_item)
        authorize = QPushButton("Authorize TikTok post")
        authorize.clicked.connect(self.authorize_queue_item)
        preview = QPushButton("Preview clip")
        preview.clicked.connect(self.preview_queue_item)
        reject = QPushButton("Reject selected")
        reject.clicked.connect(self.reject_queue_item)
        refresh = QPushButton("Refresh")
        refresh.clicked.connect(self.refresh_publish_queue)
        export_btn = QPushButton("Export approved clips")
        export_btn.clicked.connect(self.export_approved_clips)
        for button in (add, approve, preview, authorize, reject, refresh, export_btn):
            actions.addWidget(button)
        actions.addStretch(1)
        queue_layout.addLayout(actions)
        self.publish_table = QTableWidget(0, 5)
        self.publish_table.setHorizontalHeaderLabels(["Status", "Scheduled", "Video", "Caption", "Queue ID"])
        self.publish_table.setShowGrid(False)
        self.publish_table.verticalHeader().setVisible(False)
        self.publish_table.verticalHeader().setDefaultSectionSize(40)
        self.publish_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.publish_table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.publish_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        for col in (0, 1, 4):
            self.publish_table.horizontalHeader().setSectionResizeMode(col, QHeaderView.ResizeMode.ResizeToContents)
        for col in (2, 3):
            self.publish_table.horizontalHeader().setSectionResizeMode(col, QHeaderView.ResizeMode.Stretch)
        queue_layout.addWidget(self.publish_table, 1)
        self.publish_status = QLabel("Clips remain pending approval until you approve them.")
        self.publish_status.setObjectName("muted")
        queue_layout.addWidget(self.publish_status)
        layout.addWidget(queue_card, 1)

        self.tiktok_api_controls = QWidget()
        api_controls_form = QFormLayout(self.tiktok_api_controls)
        privacy_row = QHBoxLayout()
        self.tiktok_privacy_level = QComboBox()
        saved_privacy = self.settings.get("tiktok_privacy_level", "")
        self.tiktok_privacy_level.addItem(saved_privacy or "Load creator settings first", saved_privacy or "")
        self.tiktok_privacy_level.currentIndexChanged.connect(self._save_tiktok_privacy)
        load_creator = QPushButton("Load creator settings")
        load_creator.clicked.connect(self.refresh_tiktok_creator_info)
        privacy_row.addWidget(self.tiktok_privacy_level, 1)
        privacy_row.addWidget(load_creator)
        privacy_wrapper = QWidget()
        privacy_wrapper.setLayout(privacy_row)
        api_controls_form.addRow("TikTok privacy", privacy_wrapper)
        self.auto_publish_checkbox = QCheckBox(
            "Automatically submit individually authorized TikTok posts (app must stay open)"
        )
        self.auto_publish_checkbox.setChecked(bool(self.settings.get("auto_publish_enabled", False)))
        self.auto_publish_checkbox.toggled.connect(self._auto_publish_toggled)
        api_controls_form.addRow("Automatic API posting", self.auto_publish_checkbox)
        self.publish_scheduler_status = QLabel("Automatic API posting is off.")
        self.publish_scheduler_status.setObjectName("muted")
        api_controls_form.addRow("Scheduler status", self.publish_scheduler_status)
        self.tiktok_api_controls.setVisible(False)
        self.tiktok_advanced_toggle.toggled.connect(self.tiktok_api_controls.setVisible)
        layout.addWidget(self.tiktok_api_controls)
        hint = QLabel(
            "Manual export is the standard workflow. TikTok API access and automatic submission are optional "
            "advanced features requiring an approved developer app and video.publish access. Only clips you "
            "explicitly approve can be submitted."
        )
        hint.setObjectName("muted")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        self.refresh_tiktok_status()
        self.refresh_publish_queue()
        self.auto_publish_checkbox.setEnabled(bool(load_token_bundle().get("refresh_token")))
        if self.auto_publish_checkbox.isChecked() and not load_token_bundle().get("refresh_token"):
            self.auto_publish_checkbox.setChecked(False)
        return page

    def _save_tiktok_privacy(self, _index=None):
        if not hasattr(self, "tiktok_privacy_level"):
            return
        value = self.tiktok_privacy_level.currentData() or ""
        self.settings["tiktok_privacy_level"] = value
        save_settings(self.settings)

    def refresh_tiktok_creator_info(self):
        if self.tiktok_publish_worker and self.tiktok_publish_worker.isRunning():
            self.publish_scheduler_status.setText("TikTok is already checking creator settings or processing a scheduled post.")
            return
        if not load_token_bundle().get("refresh_token"):
            QMessageBox.information(self, "Connect TikTok", "Connect your TikTok account before loading creator settings.")
            return
        self.publish_scheduler_status.setText("Loading privacy options from TikTok…")
        self.tiktok_publish_worker = TikTokPublishWorker(self.publish_queue, mode="settings")
        self.tiktok_publish_worker.creator_info_ready.connect(self._tiktok_creator_info_ready)
        self.tiktok_publish_worker.failed.connect(self._tiktok_publish_failed)
        self.tiktok_publish_worker.start()

    def _tiktok_creator_info_ready(self, creator):
        if not hasattr(self, "tiktok_privacy_level"):
            return
        self._tiktok_creator_snapshot = (str(load_token_bundle().get("open_id") or ""), creator)
        options = creator.get("privacy_level_options", [])
        saved = self.settings.get("tiktok_privacy_level", "")
        self.tiktok_privacy_level.blockSignals(True)
        self.tiktok_privacy_level.clear()
        for option in options:
            self.tiktok_privacy_level.addItem(str(option), str(option))
        if options:
            index = self.tiktok_privacy_level.findData(saved)
            if index >= 0:
                self.tiktok_privacy_level.setCurrentIndex(index)
                self._save_tiktok_privacy()
                self.publish_scheduler_status.setText("TikTok creator settings loaded. Automatic submission remains " + ("enabled." if self.auto_publish_checkbox.isChecked() else "off."))
            else:
                self.tiktok_privacy_level.setCurrentIndex(-1)
                self.settings["tiktok_privacy_level"] = ""
                save_settings(self.settings)
                if self.auto_publish_checkbox.isChecked():
                    self.auto_publish_checkbox.setChecked(False)
                self.publish_scheduler_status.setText("Choose a privacy level for this TikTok account before enabling automatic submission.")
        else:
            self.tiktok_privacy_level.addItem("No privacy options returned", "")
            if self.auto_publish_checkbox.isChecked():
                self.auto_publish_checkbox.setChecked(False)
            self.publish_scheduler_status.setText("TikTok did not return any available privacy levels.")
        self.tiktok_privacy_level.blockSignals(False)
        self.auto_publish_checkbox.setEnabled(bool(load_token_bundle().get("refresh_token")) and bool(options))

    def _auto_publish_toggled(self, enabled: bool):
        if enabled and (not load_token_bundle().get("refresh_token") or not self.tiktok_privacy_level.currentData()):
            self.auto_publish_checkbox.blockSignals(True)
            self.auto_publish_checkbox.setChecked(False)
            self.auto_publish_checkbox.blockSignals(False)
            QMessageBox.information(self, "Set up scheduled publishing", "Connect TikTok and load creator settings before enabling automatic submission.")
            return
        self.settings["auto_publish_enabled"] = bool(enabled)
        save_settings(self.settings)
        if enabled:
            self.publish_scheduler_status.setText("Automatic submission is enabled. Only due clips you explicitly approved can be sent.")
            self.publish_timer.start()
            self._tick_auto_publish()
        else:
            if getattr(self, "publish_timer", None):
                self.publish_timer.stop()
            self.publish_scheduler_status.setText("Automatic publishing is off. Approved clips remain queued.")

    def _tick_auto_publish(self):
        if not hasattr(self, "auto_publish_checkbox") or not self.auto_publish_checkbox.isChecked():
            return
        privacy = self.tiktok_privacy_level.currentData()
        if not load_token_bundle().get("refresh_token"):
            self.publish_scheduler_status.setText("Scheduler paused: connect TikTok and select a valid privacy level.")
            return
        if self.tiktok_publish_worker and self.tiktok_publish_worker.isRunning():
            return
        self.tiktok_publish_worker = TikTokPublishWorker(self.publish_queue, mode="cycle", privacy_level=str(privacy or ""))
        self.tiktok_publish_worker.creator_info_ready.connect(self._tiktok_creator_info_ready)
        self.tiktok_publish_worker.cycle_finished.connect(self._tiktok_publish_cycle_finished)
        self.tiktok_publish_worker.failed.connect(self._tiktok_publish_failed)
        self.tiktok_publish_worker.start()

    def _tiktok_publish_cycle_finished(self, result):
        submitted = result.get("submitted", [])
        reconciled = result.get("reconciled", [])
        self.refresh_publish_queue()
        self.publish_scheduler_status.setText(
            f"Scheduler checked TikTok: {len(submitted)} post(s) submitted; "
            f"{len(reconciled)} publishing status(es) checked. Next check in about one minute."
        )

    def _tiktok_publish_failed(self, message):
        self.publish_scheduler_status.setText("Scheduled publishing needs attention: " + message)
        self.refresh_publish_queue()

    def refresh_tiktok_status(self):
        if not hasattr(self, "tiktok_account_status"):
            return
        bundle = load_token_bundle()
        connected = bool(bundle.get("access_token") and bundle.get("refresh_token"))
        self.tiktok_account_status.setText(
            "Optional TikTok API is connected. Manual clip export remains available."
            if connected else "No TikTok connection needed. Export approved clips and upload them manually in TikTok."
        )
        self.tiktok_disconnect_button.setEnabled(connected)
        if hasattr(self, "auto_publish_checkbox"):
            self.auto_publish_checkbox.setEnabled(connected and bool(self.tiktok_privacy_level.currentData()))
            if not connected and self.auto_publish_checkbox.isChecked():
                self.auto_publish_checkbox.setChecked(False)
        if self.tiktok_auth_worker and self.tiktok_auth_worker.isRunning():
            self.tiktok_connect_button.setEnabled(False)
        else:
            self.tiktok_connect_button.setEnabled(True)

    def connect_tiktok(self):
        client_key = self.tiktok_client_key.text().strip()
        client_secret = self.tiktok_client_secret.text().strip()
        if not client_key or not client_secret:
            QMessageBox.information(self, "TikTok developer credentials",
                                    "Enter both the Client Key and Client Secret from your TikTok Developer app.")
            return
        try:
            save_app_credentials(client_key, client_secret)
        except (TikTokOAuthError, OSError) as exc:
            QMessageBox.warning(self, "Could not save TikTok credentials", str(exc))
            return
        if self.tiktok_auth_worker and self.tiktok_auth_worker.isRunning():
            return
        self.tiktok_connect_button.setEnabled(False)
        self.tiktok_account_status.setText("Starting secure TikTok authorization…")
        self.tiktok_auth_worker = TikTokAuthWorker(client_key, client_secret)
        self.tiktok_auth_worker.authorization_url.connect(self._open_tiktok_authorization)
        self.tiktok_auth_worker.connected.connect(self._tiktok_connected)
        self.tiktok_auth_worker.failed.connect(self._tiktok_auth_failed)
        self.tiktok_auth_worker.finished.connect(self.refresh_tiktok_status)
        self.tiktok_auth_worker.start()

    def _open_tiktok_authorization(self, url):
        self.tiktok_account_status.setText("Waiting for TikTok authorization in your browser…")
        QDesktopServices.openUrl(QUrl(url))

    def _tiktok_connected(self, tokens):
        self.tiktok_client_secret.clear()
        self._tiktok_creator_snapshot = None
        self.refresh_tiktok_status()
        QMessageBox.information(self, "TikTok connected",
                                "Your TikTok account is connected securely. VODRIFT will still require approval for every post.")

    def _tiktok_auth_failed(self, message):
        self.refresh_tiktok_status()
        QMessageBox.warning(self, "TikTok connection failed", message)

    def disconnect_tiktok(self):
        if self.tiktok_publish_worker and self.tiktok_publish_worker.isRunning():
            QMessageBox.information(self, "Publishing active", "Wait for the current publishing check to finish before disconnecting.")
            return
        self._tiktok_creator_snapshot = None
        clear_tiktok_tokens()
        self.refresh_tiktok_status()
        self.publish_status.setText("TikTok disconnected. Queued clips and approval states were not changed.")

    def refresh_publish_queue(self):
        if not hasattr(self,"publish_table"): return
        rows=self.publish_queue.list_items()
        self.publish_table.setRowCount(len(rows))
        for index,item in enumerate(rows):
            values=[item["status"],item.get("scheduled_at") or "Not scheduled",
                    Path(item["video_path"]).name,item.get("caption",""),str(item["id"])]
            for column,value in enumerate(values):
                cell=QTableWidgetItem(str(value))
                if column==0: cell.setData(Qt.ItemDataRole.UserRole,item["id"])
                self.publish_table.setItem(index,column,cell)
        pending=sum(1 for item in rows if item["status"]=="pending_approval")
        self.publish_status.setText(f"{len(rows)} queued clip(s) · {pending} awaiting your approval.")

    def _selected_queue_id(self):
        if not hasattr(self,"publish_table"): return None
        selected=self.publish_table.selectionModel().selectedRows()
        if not selected: return None
        cell=self.publish_table.item(selected[0].row(),0)
        return int(cell.data(Qt.ItemDataRole.UserRole)) if cell else None

    def queue_two_clips(self):
        paths,_=QFileDialog.getOpenFileNames(self,"Choose two rendered vertical clips",
            self.settings.get("output_directory",str(Path.home()/"Videos"/"VODRIFT")),
            "MP4 videos (*.mp4)")
        if len(paths)!=2:
            QMessageBox.information(self,"Choose two clips","Select exactly two rendered vertical MP4 clips to fill today's two posting slots.")
            return
        try:
            first=time.fromisoformat(self.post_first.text().strip())
            second=time.fromisoformat(self.post_second.text().strip())
            timezone=self.post_timezone.text().strip()
            posting_day=datetime.now(ZoneInfo(timezone)).date()
            ids=schedule_two_daily(self.publish_queue,[Path(path) for path in paths],
                                   posting_day,timezone,first,second)
            self.settings["posting_timezone"]=timezone
            self.settings["posting_time_1"]=first.strftime("%H:%M")
            self.settings["posting_time_2"]=second.strftime("%H:%M")
            save_settings(self.settings)
            self.refresh_publish_queue()
            QMessageBox.information(self,"Clips queued",
                f"Added two clips to today's schedule. Both are pending your approval.\nQueue IDs: {ids[0]}, {ids[1]}")
        except (ValueError,QueueError) as exc:
            QMessageBox.warning(self,"Could not schedule clips",str(exc))

    def export_approved_clips(self):
        destination = QFileDialog.getExistingDirectory(
            self, "Choose TikTok-ready export folder",
            str(Path(self.settings.get("output_directory", str(Path.home()/"Videos"/"VODRIFT"))) / "TikTok Uploads"))
        if not destination:
            return
        try:
            exported = export_approved_clips(self.publish_queue, Path(destination))
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(Path(destination).resolve())))
            QMessageBox.information(
                self, "Clips ready for TikTok",
                f"Exported {len(exported)} approved clip(s) to:\\n{destination}\\n\\n"
                "The original videos are unchanged. Open TikTok and upload these MP4 files manually.")
        except (QueueError, OSError) as exc:
            QMessageBox.warning(self, "Could not export clips", str(exc))

    def approve_queue_item(self):
        item_id=self._selected_queue_id()
        if item_id is None:
            QMessageBox.information(self,"Select a clip","Choose a queue item first."); return
        try:
            self.publish_queue.approve(item_id)
            self.refresh_publish_queue()
        except QueueError as exc: QMessageBox.warning(self,"Approval failed",str(exc))

    def preview_queue_item(self):
        item_id = self._selected_queue_id()
        item = next((row for row in self.publish_queue.list_items() if row["id"] == item_id), None)
        if not item or not Path(item["video_path"]).is_file():
            QMessageBox.information(self, "Preview unavailable", "Select an existing rendered clip first.")
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(item["video_path"]))

    def authorize_queue_item(self):
        item_id = self._selected_queue_id()
        item = next((row for row in self.publish_queue.list_items() if row["id"] == item_id), None)
        if not item or item["status"] not in {"pending_approval", "approved"} or not item.get("scheduled_at"):
            QMessageBox.information(self, "Select scheduled clip", "Select a pending or approved scheduled clip.")
            return
        snapshot = self._tiktok_creator_snapshot
        account_id = str(load_token_bundle().get("open_id") or "")
        if not account_id or not snapshot or snapshot[0] != account_id:
            QMessageBox.information(self, "Load TikTok creator settings", "Connect TikTok and load creator settings before authorizing each post.")
            return
        creator = snapshot[1]
        options = [str(value) for value in creator.get("privacy_level_options", [])]
        nickname = creator.get("creator_nickname") or creator.get("creator_username")
        if not options or not nickname:
            QMessageBox.information(self, "Creator unavailable", "TikTok did not return the account name or privacy options.")
            return
        privacy, accepted = QInputDialog.getItem(self, "Choose visibility", "Select a privacy level for this post:",
            ["Choose visibility…"] + options, 0, False)
        if not accepted or privacy not in options:
            return
        confirmation = (
            f"Account: {nickname}\nVideo: {Path(item['video_path']).name}\n"
            f"Caption: {item.get('caption') or '(none)'}\nScheduled: {item['scheduled_at']}\n"
            f"Visibility: {privacy}\nComments, duet and stitch: disabled.\n\n"
            "Confirm that you reviewed the video, have the rights to publish it, and consent to VODRIFT uploading this exact clip to the displayed account at the scheduled time. TikTok's terms and content rules apply."
        )
        if QMessageBox.question(self, "Authorize TikTok upload", confirmation) != QMessageBox.StandardButton.Yes:
            return
        try:
            self.publish_queue.authorize_tiktok(item_id, account_id, privacy)
            self.refresh_publish_queue()
        except QueueError as exc:
            QMessageBox.warning(self, "Authorization failed", str(exc))

    def reject_queue_item(self):
        item_id=self._selected_queue_id()
        if item_id is None:
            QMessageBox.information(self,"Select a clip","Choose a queue item first."); return
        try:
            self.publish_queue.reject(item_id)
            self.refresh_publish_queue()
        except QueueError as exc: QMessageBox.warning(self,"Could not reject clip",str(exc))

    def _hardware_page(self):
        page,layout=self._page("Hardware","Hardware-aware defaults keep VODRIFT usable on modest PCs.")
        self.hardware_panel=panel(); self.hardware_layout=QFormLayout(self.hardware_panel); self.hardware_layout.setContentsMargins(20,20,20,20)
        layout.addWidget(self.hardware_panel)
        refresh=QPushButton("Refresh hardware detection"); refresh.clicked.connect(self.refresh_hardware)
        layout.addWidget(refresh,alignment=Qt.AlignmentFlag.AlignLeft); layout.addStretch(1)
        self.refresh_hardware(); return page

    def _settings_page(self):
        page, layout = self._page(
            "Settings",
            "Make VODRIFT feel right on your system. Your media and processing preferences stay local."
        )
        general = panel()
        general.setProperty("designRole", "card")
        form = QFormLayout(general)
        form.setContentsMargins(20, 18, 20, 18)
        form.setVerticalSpacing(14)
        self.theme_combo = QComboBox()
        self.theme_combo.addItems(["System", "Midnight", "Snow", "Matrix", "Neon"])
        self.theme_combo.setCurrentText(self.settings.get("theme", "System"))
        self.theme_combo.currentTextChanged.connect(self._apply_theme)
        self.profile_combo = QComboBox()
        self.profile_combo.addItems(["Auto", "Lite", "Balanced", "Performance"])
        self.profile_combo.setCurrentText(self.settings.get("profile", "Auto"))
        self.output_edit = QLineEdit(
            self.settings.get("output_directory", str(Path.home() / "Videos" / "VODRIFT"))
        )
        choose = QPushButton("Browse…")
        choose.clicked.connect(self.choose_output)
        row = QHBoxLayout()
        row.addWidget(self.output_edit, 1)
        row.addWidget(choose)
        wrapper = QWidget()
        wrapper.setLayout(row)
        form.addRow("Appearance", self.theme_combo)
        form.addRow("Processing profile", self.profile_combo)
        form.addRow("Clip output folder", wrapper)

        self.watch_folders_checkbox = QCheckBox("Automatically monitor recording folders")
        self.watch_folders_checkbox.setChecked(bool(self.settings.get("watch_folders_enabled", False)))
        self.watch_folders_edit = QLineEdit("; ".join(self.settings.get("watched_folders", [])))
        self.watch_folders_edit.setPlaceholderText("Folder paths separated by semicolons")
        watch_row = QHBoxLayout()
        watch_row.addWidget(self.watch_folders_edit, 1)
        browse_watch = QPushButton("Add folder…")
        browse_watch.clicked.connect(self.choose_watched_folder)
        watch_row.addWidget(browse_watch)
        watch_wrapper = QWidget()
        watch_wrapper.setLayout(watch_row)
        form.addRow("Watched folders", watch_wrapper)
        form.addRow("Folder monitoring", self.watch_folders_checkbox)
        self.watch_status = QLabel("Folder monitoring is disabled.")
        self.watch_status.setObjectName("muted")
        form.addRow("Watcher status", self.watch_status)
        layout.addWidget(general)

        intelligence = panel()
        intelligence.setProperty("designRole", "card")
        intelligence_layout = QVBoxLayout(intelligence)
        intelligence_layout.setContentsMargins(20, 18, 20, 18)
        intelligence_title = QLabel("CLIP INTELLIGENCE")
        intelligence_title.setObjectName("eyebrow")
        intelligence_layout.addWidget(intelligence_title)
        self.visual_ai_checkbox = QCheckBox(
            "Analyze visual activity to improve highlight ranking (local, lightweight)"
        )
        self.visual_ai_checkbox.setChecked(bool(self.settings.get("use_visual_analysis", True)))
        self.speech_ai_checkbox = QCheckBox(
            "Use Whisper speech cues for Find highlights and automatic clips\nFind highlights transcribes the first 30 minutes. First use may download a model."
        )
        self.speech_ai_checkbox.setChecked(bool(self.settings.get("use_speech_ai", False)))
        self.scene_ai_checkbox = QCheckBox(
            "Use optional PySceneDetect scene transitions in highlight ranking"
        )
        self.scene_ai_checkbox.setChecked(bool(self.settings.get("use_scene_detection", False)))
        for checkbox in (self.visual_ai_checkbox, self.speech_ai_checkbox, self.scene_ai_checkbox):
            intelligence_layout.addWidget(checkbox)
        tip = QLabel(
            "Visual analysis samples grayscale frames locally and detects sustained activity, not specific game "
            "events. Whisper and scene detection are optional dependencies; their models or packages may need "
            "to be installed separately."
        )
        tip.setObjectName("muted")
        tip.setWordWrap(True)
        intelligence_layout.addWidget(tip)
        layout.addWidget(intelligence)

        save_row = QHBoxLayout()
        save = QPushButton("Save preferences")
        save.setObjectName("primary")
        save.clicked.connect(self.save_preferences)
        save_row.addWidget(save)
        save_row.addStretch(1)
        layout.addLayout(save_row)

        updates = panel()
        updates.setProperty("designRole", "card")
        update_layout = QHBoxLayout(updates)
        update_layout.setContentsMargins(18, 14, 18, 14)
        update_copy = QVBoxLayout()
        update_title = QLabel("APPLICATION UPDATES")
        update_title.setObjectName("eyebrow")
        self.update_status = QLabel(f"Installed version: {CURRENT_VERSION}")
        self.update_status.setObjectName("muted")
        update_copy.addWidget(update_title)
        update_copy.addWidget(self.update_status)
        self.update_button = QPushButton("Check for updates")
        self.update_button.clicked.connect(self.check_for_updates)
        update_layout.addLayout(update_copy, 1)
        update_layout.addWidget(self.update_button)
        layout.addWidget(updates)
        layout.addStretch(1)
        return page

    @staticmethod
    def _duration(value):
        if value is None:return "—"
        seconds=int(value); return f"{seconds//3600:02}:{(seconds%3600)//60:02}:{seconds%60:02}"

    @staticmethod
    def _size(value):
        if value is None:return "—"
        size=float(value)
        for unit in ("B","KB","MB","GB","TB"):
            if size<1024 or unit=="TB":return f"{size:.1f} {unit}"
            size/=1024
        return "—"

    def refresh_overview(self):
        count = len(self.db.list_vods())
        self.stat_vods.value_label.setText(str(count))
        self.hero_title.setText("Create your next clip" if count else "Start with a recording")
        self.stat_profile.value_label.setText(self.settings.get("profile","Auto"))
        self.stat_gpu.value_label.setText("Yes" if self.hardware.get("gpu") else "Not detected")
        access,_=load_tokens(); self.stat_twitch.value_label.setText("Connected" if access else "Not connected")

    def _sync_library_actions(self):
        selected = self.table.selectionModel().selectedRows()
        self.library_actions.setVisible(bool(selected))
        vod = self.db.get_vod(int(self.table.item(selected[0].row(), 0).data(Qt.ItemDataRole.UserRole))) if selected and self.table.item(selected[0].row(), 0) else None
        self.download_action_button.setEnabled(bool(vod and vod.get("external_id")) and not (self.twitch_download_worker and self.twitch_download_worker.isRunning()))

    def refresh_library(self,*_):
        if not hasattr(self,"table"):return
        rows=self.db.list_vods(self.search.text() if hasattr(self,"search") else "")
        selected = self.table.selectionModel().selectedRows()
        current = self.table.item(selected[0].row(), 0) if selected else None
        selected_id = current.data(Qt.UserRole) if current else None
        self.table.clearSelection()
        self.table.setVisible(bool(rows))
        self.library_empty.setVisible(not rows)
        self.library_empty.setText("No matches. Try another title or clear the search."
                                   if self.search.text() else "Import a video or folder to get started")
        self.table.setRowCount(len(rows))
        for i,item in enumerate(rows):
            values=[item["title"],item.get("source","local").title(),self._duration(item.get("duration_seconds")),self._size(item.get("file_size")),item["file_path"]]
            for j,value in enumerate(values):
                cell=QTableWidgetItem(str(value))
                if j==0:cell.setData(Qt.ItemDataRole.UserRole,item["id"])
                self.table.setItem(i,j,cell)
            if item["id"] == selected_id:
                self.table.selectRow(i)
        self._sync_library_actions()
        if hasattr(self, "library_summary"):
            local_count = sum(1 for item in rows if item.get("source") == "local")
            twitch_count = sum(1 for item in rows if item.get("source") == "twitch")
            self.library_summary.setText(
                f"Recordings ({len(rows)})"
            )
        self.library_status.setText(
            f"Local files  {local_count}     ·     Twitch references  {twitch_count}"
            if rows else "Importing leaves your original files in place."
        )
        if hasattr(self, "clip_source_table"):
            self._refresh_clip_sources()

    def _refresh_clip_sources(self):
        if not hasattr(self, "clip_source_table"):
            return
        rows = self.db.list_vods()
        table = self.clip_source_table
        self.sources_empty.setVisible(not rows)
        table.setVisible(bool(rows))
        previous_id = None
        selected = table.selectionModel().selectedRows()
        if selected:
            current = table.item(selected[0].row(), 0)
            if current:
                previous_id = current.data(Qt.ItemDataRole.UserRole)
        table.setRowCount(len(rows))
        selected_row = None
        for index, item in enumerate(rows):
            title = QTableWidgetItem(str(item.get("title") or "Untitled recording"))
            title.setData(Qt.ItemDataRole.UserRole, item["id"])
            table.setItem(index, 0, title)
            table.setItem(index, 1, QTableWidgetItem(self._duration(item.get("duration_seconds"))))
            table.setItem(index, 2, QTableWidgetItem(
                "LOCAL FILE" if item.get("source") == "local" else "TWITCH"
            ))
            if previous_id is not None and item["id"] == previous_id:
                selected_row = index
        if selected_row is not None:
            table.selectRow(selected_row)
        elif rows:
            table.selectRow(0)
        else:
            self._clip_source_changed(-1, 0, -1, 0)

    def _clip_source_changed(self, current_row, current_column, previous_row, previous_column):
        if not hasattr(self, "clip_source_title"):
            return
        if current_row < 0 or not hasattr(self, "clip_source_table"):
            self.clip_source_title.setText("Choose a recording")
            self.clip_source_meta.setText("Import a local video to start creating clips.")
            self.clip_open_source_button.setEnabled(False)
            self.clip_create_button.setEnabled(False)
            self.clip_vertical_button.setEnabled(False)
            return
        cell = self.clip_source_table.item(current_row, 0)
        vod = self.db.get_vod(int(cell.data(Qt.ItemDataRole.UserRole))) if cell else None
        if not vod:
            return
        self.clip_source_title.setText(vod.get("title") or "Untitled recording")
        duration = self._duration(vod.get("duration_seconds"))
        source = vod.get("source", "local")
        path = Path(vod.get("file_path") or "")
        exists = source == "local" and path.is_file()
        self.clip_source_meta.setText(
            f"{duration}  ·  {'Local video file' if exists else 'Twitch reference' if source == 'twitch' else 'File unavailable'}\n"
            f"{path.name if source == 'local' else 'Import the authorized local video file to edit this VOD.'}"
        )
        self.clip_open_source_button.setEnabled(exists)
        self.clip_create_button.setEnabled(exists)
        self.clip_vertical_button.setEnabled(exists)

    def _open_clip_source(self):
        vod = self._selected_vod()
        if not vod or vod.get("source") != "local":
            return
        path = Path(vod.get("file_path") or "")
        if path.is_file():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))
        else:
            QMessageBox.warning(self, "File not found", "This recording is no longer at its saved location.")

    def _start_import(self, paths: list[Path], folder: Path | None = None):
        if self.import_worker and self.import_worker.isRunning():
            QMessageBox.information(self, "Import already running", "Let the current import finish first.")
            return
        if not paths and folder is None:
            QMessageBox.information(self, "No videos found", "No supported video files were selected.")
            return
        self.import_button.setEnabled(False)
        self.import_folder_button.setEnabled(False)
        description = f"recordings from {folder}" if folder is not None else f"{len(paths)} recording(s)"
        self.statusBar().showMessage(f"Importing {description} in the background…")
        self.library_status.setText(f"Scanning and probing {description}…")
        self.import_worker=ImportWorker(self.db.path, paths, folder)
        self.import_worker.progress_import.connect(self._import_progress)
        self.import_worker.finished_import.connect(self._import_ready)
        self.import_worker.failed_import.connect(self._import_failed)
        self.import_worker.start()

    def _import_progress(self, current: int, total: int, filename: str):
        self.library_status.setText(f"Importing {current}/{total}: {filename}")
        self.statusBar().showMessage(f"Importing recording {current} of {total}…")

    def _import_ready(self, count: int, errors):
        self.import_button.setEnabled(True)
        self.import_folder_button.setEnabled(True)
        self.refresh_library()
        self.refresh_overview()
        message=f"Imported or updated {count} local recording(s)."
        if errors:
            message+="\n\n"+"\n".join(errors[:8])
        self.statusBar().showMessage(f"Import complete: {count} recording(s).", 7000)
        QMessageBox.information(self, "Import complete", message)

    def _import_failed(self, message: str):
        self.import_button.setEnabled(True)
        self.import_folder_button.setEnabled(True)
        self.statusBar().showMessage("Import failed.", 7000)
        QMessageBox.warning(self, "Import failed", message)

    def import_folder(self):
        folder=QFileDialog.getExistingDirectory(self,"Choose recording folder",str(Path.home()/ "Videos"))
        if not folder:return
        self._start_import([], Path(folder))

    def show_processing_history(self):
        vod=self._selected_vod()
        if not vod:
            QMessageBox.information(self,"Select a VOD","Choose a recording first.")
            return
        history=self.db.list_processing_history(vod["id"])
        if not history:
            QMessageBox.information(self,"Processing history","No processing history has been recorded for this VOD yet.")
            return
        lines=[f'{item["started_at"]} · {item["operation"]} · {item["status"]} · {item["details"]}' for item in history]
        QMessageBox.information(self,"Processing history","\n".join(lines[:30]))

    def import_videos(self):
        paths,_=QFileDialog.getOpenFileNames(
            self,"Import recordings",str(Path.home()),
            "Video files ("+" ".join("*"+x for x in sorted(VIDEO_SUFFIXES))+")"
        )
        if not paths:return
        self._start_import([Path(raw) for raw in paths])

    def _selected_vod(self):
        source_table = self.clip_source_table if self.stack.currentIndex() == 3 and hasattr(self, "clip_source_table") else self.table
        rows = source_table.selectionModel().selectedRows()
        if not rows:return None
        item=source_table.item(rows[0].row(),0)
        return self.db.get_vod(int(item.data(Qt.ItemDataRole.UserRole))) if item else None

    def remove_selected(self):
        vod=self._selected_vod()
        if not vod:
            QMessageBox.information(self,"Select a recording","Choose a VOD first."); return
        answer=QMessageBox.question(self,"Remove entry","Remove this entry from the library? Original video files are never deleted.")
        if answer==QMessageBox.StandardButton.Yes:
            self.db.remove_vod(vod["id"]); self.refresh_library(); self.refresh_overview()

    def open_selected(self):
        vod=self._selected_vod()
        if not vod:
            QMessageBox.information(self,"Select a recording","Choose a VOD first."); return
        if vod.get("source")=="twitch" and vod.get("video_url"):
            QDesktopServices.openUrl(QUrl(vod["video_url"])); return
        path=Path(vod["file_path"])
        if path.is_file():QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))
        else:QMessageBox.warning(self,"File not found","This recording has moved or is no longer available.")


    def _get_twitch_recording(self, vod=None):
        if not isinstance(vod, dict):
            vod = self._selected_vod()
        if not vod or not vod.get("external_id"):
            QMessageBox.information(self, "Select Twitch VOD", "Choose an archived Twitch broadcast first.")
            return
        dialog = QMessageBox(self)
        dialog.setWindowTitle("Get Twitch VOD")
        dialog.setText("Get the footage for: " + vod["title"])
        dialog.setInformativeText("Experimental direct download works only for your own public archives. It uses an unofficial download engine and may fail. Use it only if permitted by Twitch and applicable rights. The direct option also prepares two clips for approval. Alternatively, download through Video Producer and attach the completed file.")
        automatic = dialog.addButton("Download and prepare clips (beta)", QMessageBox.ButtonRole.ActionRole)
        producer = dialog.addButton("Open Video Producer", QMessageBox.ButtonRole.ActionRole)
        attach = dialog.addButton("Attach downloaded file", QMessageBox.ButtonRole.AcceptRole)
        dialog.addButton(QMessageBox.StandardButton.Cancel)
        dialog.exec()
        if dialog.clickedButton() == automatic:
            self._start_twitch_download(vod)
            return
        if dialog.clickedButton() == producer:
            QDesktopServices.openUrl(QUrl("https://dashboard.twitch.tv/content/video-producer"))
            return
        if dialog.clickedButton() != attach:
            return
        path, _ = QFileDialog.getOpenFileName(self, "Choose the completed VOD download",
            str(Path.home() / "Downloads"), "Video files (" + " ".join("*" + x for x in sorted(VIDEO_SUFFIXES)) + ")")
        if not path:
            return
        try:
            source = Path(path)
            duration = probe_duration(source)
            if duration is None:
                raise ValueError("Cannot verify this video. Make sure the download is finished and FFprobe is installed.")
            self.db.attach_twitch_recording(vod["id"], source, duration)
        except Exception as exc:
            QMessageBox.warning(self, "Could not attach VOD", str(exc))
            return
        self.refresh_library()
        self.refresh_overview()
        if self.settings.get("auto_twitch_enabled", False):
            try:
                self._queue_daily_batch(self.db.get_vod(vod["id"]), automatic=True)
                return
            except Exception as exc:
                self.statusBar().showMessage("Automatic clip preparation needs attention: " + str(exc))
        QMessageBox.information(self, "VOD ready", "Footage linked. Select Find highlights, Create clip or Daily batch to continue.")

    def _start_media_setup(self):
        if self.media_setup_worker and self.media_setup_worker.isRunning():
            return
        if QMessageBox.question(self, 'Install media tools', 'Install the FFmpeg package through Windows Package Manager? This downloads third-party software and requires an internet connection.') != QMessageBox.StandardButton.Yes:
            return
        self.media_setup_button.setEnabled(False)
        self.media_setup_button.setText('Installing media tools…')
        self.media_setup_worker = MediaSetupWorker()
        self.media_setup_worker.setup_ready.connect(self._media_setup_ready)
        self.media_setup_worker.setup_failed.connect(self._media_setup_failed)
        self.media_setup_worker.start()

    def _media_setup_ready(self):
        self.media_setup_button.setText('Media tools ready')
        self.statusBar().showMessage('FFmpeg and FFprobe installed and detected.', 10000)
        self._auto_attempted_ids.clear()
        self._tick_auto_twitch()

    def _media_setup_failed(self, message):
        self.media_setup_button.setEnabled(True)
        self.media_setup_button.setText('Install FFmpeg / FFprobe')
        QMessageBox.warning(self, 'Media setup failed', message)

    def _start_twitch_download(self, vod, *, automatic=False):
        if not media_tools_ready():
            if automatic:
                self.twitch_status.setText('Automatic acquisition paused: install FFmpeg / FFprobe on the Twitch page.')
            else:
                self._start_media_setup()
            return
        if self.twitch_download_worker and self.twitch_download_worker.isRunning():
            QMessageBox.information(self, "Download running", "Only one VOD download can run at a time.")
            return
        client_id = self.twitch_client_id.text().strip()
        if not client_id or not load_tokens()[0]:
            QMessageBox.information(self, "Connect Twitch", "Connect your Twitch account first.")
            return
        self._download_vod_id = vod["id"]
        self._automatic_download = automatic
        folder = Path(self.settings.get("output_directory", str(Path.home() / "Videos" / "VODRIFT"))) / "Twitch archives"
        worker = TwitchDownloadWorker(client_id, str(vod["external_id"]), folder)
        self.twitch_download_worker = worker
        worker.progress_download.connect(self._twitch_download_progress)
        worker.result_download.connect(self._twitch_download_ready)
        worker.failed_download.connect(self._twitch_download_failed)
        worker.cancelled_download.connect(self._twitch_download_cancelled)
        worker.finished.connect(self._twitch_download_finished)
        self.download_action_button.setEnabled(False)
        self.cancel_download_button.setEnabled(True)
        self.cancel_download_button.setVisible(True)
        self.statusBar().showMessage("Verifying Twitch archive ownership…")
        worker.start()

    def _cancel_twitch_download(self):
        if self.twitch_download_worker and self.twitch_download_worker.isRunning():
            self.twitch_download_worker.requestInterruption()
            self.cancel_download_button.setEnabled(False)
            self.statusBar().showMessage("Cancelling download safely…")

    def _twitch_download_progress(self, progress):
        done, total = progress["downloaded_bytes"], progress["total_bytes"]
        speed, eta = progress.get("speed"), progress.get("eta")
        message = f"Downloading VOD: {done / 1048576:.0f} MiB"
        if total:
            message += f" / {total / 1048576:.0f} MiB ({min(100, done * 100 / total):.0f}%)"
        if speed:
            message += f" · {speed / 1048576:.1f} MiB/s"
        if eta is not None:
            message += f" · {int(eta)}s remaining"
        self.statusBar().showMessage(message)

    def _twitch_download_ready(self, result):
        source, duration = result
        try:
            self.db.attach_twitch_recording(self._download_vod_id, source, duration)
        except Exception as exc:
            self._twitch_download_failed("File saved at " + str(source) + ". Could not attach: " + str(exc))
            return
        self.refresh_library()
        self.refresh_overview()
        self.statusBar().showMessage("Twitch VOD downloaded and ready for clipping.", 10000)
        if not self._closing_download:
            vod = self.db.get_vod(self._download_vod_id)
            if self._automatic_download and not self.settings.get("auto_twitch_enabled", False):
                return
            if vod:
                try:
                    self._queue_daily_batch(vod, automatic=True)
                except Exception as exc:
                    self.statusBar().showMessage("Automatic clip preparation needs attention: " + str(exc))
            else:
                QMessageBox.information(self, "VOD ready", "Download complete. The archive is now linked to its Twitch entry.")

    def _twitch_download_failed(self, message):
        self.statusBar().showMessage("Twitch download failed: " + message, 10000)
        if self._automatic_download:
            self.twitch_status.setText("Automatic download failed. Use Get Twitch VOD to retry or attach a creator download.")
        if not self._closing_download and not self._automatic_download:
            QMessageBox.warning(self, "Twitch download failed", message + "\n\nYou can still use Twitch Video Producer and attach the downloaded file.")

    def _twitch_download_cancelled(self):
        self.statusBar().showMessage("Twitch download cancelled.", 10000)

    def _twitch_download_finished(self):
        self.cancel_download_button.setVisible(False)
        self._sync_library_actions()
        if self._closing_download:
            self.close()

    def analyze_selected_vod(self):
        vod = self._selected_vod()
        if not vod:
            QMessageBox.information(self, "Select a VOD", "Choose a local recording in the library first.")
            return
        if vod.get("source") != "local":
            self._get_twitch_recording(vod)
            return
        source = Path(vod["file_path"])
        if not source.is_file():
            QMessageBox.warning(self, "File not found", "The selected recording is no longer available.")
            return
        if self.highlight_worker and self.highlight_worker.isRunning():
            QMessageBox.information(self, "Analysis running", "VODRIFT is already analyzing a recording.")
            return
        use_speech = bool(self.settings.get("use_speech_ai", False))
        mode = "audio and Whisper speech cues" if use_speech else "audio"
        self.db.record_processing(vod["id"], "audio_highlight_analysis", "running",
                                  f"Analyzing {mode}.", finished=False)
        self.statusBar().showMessage(f"Analyzing {mode} for potential highlights…")
        self.highlight_worker = HighlightWorker(source, use_speech=use_speech)
        self.highlight_worker.finished_analysis.connect(lambda results: self._highlights_ready(source, results, vod["id"]))
        self.highlight_worker.failed_analysis.connect(lambda message: self._highlights_failed(message, vod["id"]))
        self.highlight_worker.start()

    def create_daily_batch_selected(self):
        vod = self._selected_vod()
        if not vod:
            QMessageBox.information(self, "Select a VOD", "Choose a local recording in the library first.")
            return
        if vod.get("source") != "local":
            self._get_twitch_recording(vod)
            return
        source = Path(vod["file_path"])
        if not source.is_file():
            QMessageBox.warning(self, "File not found", "The selected recording is no longer available.")
            return
        try:
            self._queue_daily_batch(vod)
        except Exception as exc:
            QMessageBox.warning(self, "Could not queue pipeline", str(exc))

    def _queue_daily_batch(self, vod, *, automatic=False):
        source = Path(vod["file_path"])
        if not source.is_file():
            raise ValueError("Source footage is missing.")
        if not media_tools_ready():
            raise ValueError('Install FFmpeg / FFprobe from the Twitch page first.')
        if any(j["kind"] == "daily_clip_pipeline" and (j.get("payload") or {}).get("vod_id") == vod["id"] and j["status"] in {"queued", "running", "paused", "completed"} for j in self.job_queue.list_jobs()):
            return
        timezone = self.settings.get("posting_timezone", "UTC")
        try:
            first = time.fromisoformat(self.settings.get("posting_time_1", "12:00"))
            second = time.fromisoformat(self.settings.get("posting_time_2", "18:00"))
            now = datetime.now(ZoneInfo(timezone))
            posting_day = now.date()
            if automatic:
                occupied = set()
                for item in self.publish_queue.list_items():
                    if item.get("scheduled_at") and item.get("status") != "rejected":
                        occupied.add(datetime.fromisoformat(item["scheduled_at"]).astimezone(ZoneInfo(timezone)).date())
                for job in self.job_queue.list_jobs(("queued", "running", "paused")):
                    payload = job.get("payload") or {}
                    if job["kind"] == "daily_clip_pipeline" and payload.get("posting_day"):
                        occupied.add(date.fromisoformat(payload["posting_day"]))
                if now.time() >= first:
                    posting_day += timedelta(days=1)
                while posting_day in occupied:
                    posting_day += timedelta(days=1)
        except Exception as exc:
            raise ValueError("Invalid schedule: " + str(exc)) from exc
        output = Path(self.settings.get("output_directory", str(Path.home() / "Videos" / "VODRIFT")))
        self.db.record_processing(
            vod["id"], "daily_clip_pipeline", "running",
            "Queued for background highlight analysis and vertical rendering.", finished=False
        )
        try:
            job_id = self.job_queue.enqueue("daily_clip_pipeline", {
                "vod_id": vod["id"],
                "automatic": automatic,
                "source": str(source),
                "output": str(output),
                "posting_day": posting_day.isoformat(),
                "timezone": timezone,
                "first_post": first.isoformat(),
                "second_post": second.isoformat(),
                "use_speech": bool(self.settings.get("use_speech_ai", False)),
                "use_visual_analysis": bool(self.settings.get("use_visual_analysis", True)),
                "use_scene_detection": bool(self.settings.get("use_scene_detection", False)),
            })
        except (JobError, OSError, ValueError) as exc:
            self.db.record_processing(vod["id"], "daily_clip_pipeline", "failed", str(exc))
            raise
        self.statusBar().showMessage(f"Daily clip job #{job_id} queued. Processing in the background…")

    def _selected_job_id(self):
        if not hasattr(self, "job_table"):
            return None
        selected = self.job_table.selectionModel().selectedRows()
        if not selected:
            return None
        cell = self.job_table.item(selected[0].row(), 0)
        return int(cell.data(Qt.ItemDataRole.UserRole)) if cell else None

    def refresh_job_table(self):
        if not hasattr(self, "job_table"):
            return
        selected_id = self._selected_job_id()
        rows = self.job_queue.list_jobs()
        self.jobs_empty.setVisible(not rows)
        self.job_controls.setVisible(bool(rows))
        self.job_table.setVisible(bool(rows))
        self.job_table.setRowCount(min(len(rows), 100))
        active = 0
        for index, item in enumerate(rows[:100]):
            if item["status"] in {"queued", "running", "paused"}:
                active += 1
            checkpoint = item.get("checkpoint")
            checkpoint_text = checkpoint.get("name", "") if isinstance(checkpoint, dict) else ""
            values = [str(item["id"]), item["kind"], item["status"],
                      f'{item["progress"]:.0f}%', item.get("message", ""), checkpoint_text]
            for column, value in enumerate(values):
                cell = QTableWidgetItem(str(value))
                if column == 0:
                    cell.setData(Qt.ItemDataRole.UserRole, item["id"])
                if column == 5 and checkpoint:
                    cell.setToolTip(json.dumps(checkpoint, indent=2, ensure_ascii=False))
                self.job_table.setItem(index, column, cell)
            if item["id"] == selected_id:
                self.job_table.selectRow(index)
        self.job_status.setText(
            f"{active} active or paused  ·  Showing {min(len(rows), 100)} of {len(rows)} jobs"
            if rows else "Queued clips and render progress will appear here."
        )
        self.job_status.setAlignment(Qt.AlignLeft if rows else Qt.AlignCenter)
        manual_render_active = any(
            item["kind"] == "manual_clip_render" and item["status"] in {"queued", "running", "paused"}
            for item in rows
        )
        if hasattr(self, "clip_action_button"):
            self.clip_action_button.setEnabled(not manual_render_active)
            self.vertical_action_button.setEnabled(not manual_render_active)

    def pause_selected_job(self):
        job_id = self._selected_job_id()
        if job_id is None:
            return
        try:
            self.job_queue.pause_queued(job_id)
            self.refresh_job_table()
        except JobError as exc:
            QMessageBox.information(self, "Cannot pause job", str(exc) + " Running renders are not interrupted mid-FFmpeg operation.")

    def resume_selected_job(self):
        job_id = self._selected_job_id()
        if job_id is None:
            return
        try:
            self.job_queue.resume(job_id)
            self.refresh_job_table()
        except JobError as exc:
            QMessageBox.information(self, "Cannot resume job", str(exc))

    def cancel_selected_job(self):
        job_id = self._selected_job_id()
        if job_id is None:
            return
        try:
            self.job_queue.cancel(job_id)
            self.refresh_job_table()
        except JobError as exc:
            QMessageBox.information(self, "Cannot cancel job", str(exc) + " Running jobs are allowed to reach a safe checkpoint.")

    def retry_selected_job(self):
        job_id = self._selected_job_id()
        if job_id is None:
            return
        try:
            self.job_queue.retry(job_id)
            self.refresh_job_table()
        except JobError as exc:
            QMessageBox.information(self, "Cannot retry job", str(exc))

    def _on_job_event(self, event: str, payload: dict):
        self.refresh_job_table()
        if event == "started":
            self.statusBar().showMessage(f"Running background job #{payload.get('id', '?')}…")
        elif event == "completed":
            job = payload if isinstance(payload, dict) else {}
            if job.get("kind") == "manual_clip_render":
                render_kind = (job.get("payload") or {}).get("kind", "clip")
                output = (job.get("payload") or {}).get("destination", "")
                self.refresh_clip_library()
                self.statusBar().showMessage(f"Render job #{job.get('id', '?')} completed.", 7000)
                if not self._close_after_jobs:
                    if render_kind in {"vertical", "layered_vertical"}:
                        QMessageBox.information(
                            self, "Vertical clip created",
                            f"Saved a new 9:16 MP4. It has not been published.\n\n{output}\n\n"
                            "Use Publishing to schedule it for review and approval."
                        )
                    else:
                        QMessageBox.information(self, "Clip created", f"Saved new clip:\n{output}")
            else:
                self.statusBar().showMessage(f"Job #{job.get('id', '?')} completed. Clips are awaiting your approval.")
                self.refresh_publish_queue()
                self.refresh_clip_library()
            QTimer.singleShot(7000, self.statusBar().clearMessage)
        elif event == "failed":
            job = payload.get("job", {})
            error = payload.get("error", "Unknown background job error")
            self.statusBar().showMessage(f"Job #{job.get('id', '?')} failed.")
            if not self._close_after_jobs and not (job.get("payload") or {}).get("automatic"):
                if job.get("kind") == "manual_clip_render":
                    render_kind = (job.get("payload") or {}).get("kind", "clip")
                    title = "Vertical render failed" if render_kind == "vertical" else "Clip failed"
                    QMessageBox.warning(self, title, error)
                else:
                    QMessageBox.warning(self, "Background job failed", error)
        elif event == "worker_error":
            self.statusBar().showMessage("Background worker encountered an internal error.")

    def _close_when_import_finishes(self):
        self._close_after_import = False
        self.close()

    def _close_when_twitch_fetch_finishes(self):
        self._close_after_twitch_fetch = False
        self.close()

    def _close_when_tiktok_auth_finishes(self):
        self._close_after_tiktok_auth = False
        self.close()

    def _close_when_publish_worker_finishes(self):
        self._close_after_publish_worker = False
        self.close()

    def _finish_close_when_jobs_stop(self):
        if not self.job_worker.running:
            self.shutdown_timer.stop()
            self._close_after_jobs = False
            self.close()

    def closeEvent(self, event):
        if getattr(self, "twitch_auto_timer", None):
            self.twitch_auto_timer.stop()
        if self.media_setup_worker and self.media_setup_worker.isRunning():
            event.ignore()
            self.statusBar().showMessage('Media tool installation is still running.')
            return
        if getattr(self, "twitch_download_worker", None) and self.twitch_download_worker.isRunning():
            event.ignore()
            self._closing_download = True
            self._cancel_twitch_download()
            return
        if getattr(self, "publish_timer", None):
            self.publish_timer.stop()
        if getattr(self, "tiktok_publish_worker", None) and self.tiktok_publish_worker.isRunning():
            event.ignore()
            self.statusBar().showMessage("Waiting for the TikTok publishing check to finish safely…")
            if not self._close_after_publish_worker:
                self._close_after_publish_worker = True
                self.tiktok_publish_worker.finished.connect(self._close_when_publish_worker_finishes)
            return
        if getattr(self, "import_worker", None) and self.import_worker.isRunning():
            event.ignore()
            self.statusBar().showMessage("Waiting for the recording import to finish before closing.")
            if not self._close_after_import:
                self._close_after_import = True
                self.import_worker.finished.connect(self._close_when_import_finishes)
            return
        if getattr(self, "twitch_vod_worker", None) and self.twitch_vod_worker.isRunning():
            event.ignore()
            self.statusBar().showMessage("Waiting for the Twitch VOD request to finish before closing.")
            if not self._close_after_twitch_fetch:
                self._close_after_twitch_fetch = True
                self.twitch_vod_worker.finished.connect(self._close_when_twitch_fetch_finishes)
            return
        if getattr(self, "tiktok_auth_worker", None) and self.tiktok_auth_worker.isRunning():
            event.ignore()
            self.statusBar().showMessage("Cancelling the pending TikTok authorization before closing…")
            if not self._close_after_tiktok_auth:
                self._close_after_tiktok_auth = True
                self.tiktok_auth_worker.cancel()
                self.tiktok_auth_worker.finished.connect(self._close_when_tiktok_auth_finishes)
            return
        if getattr(self, "job_worker", None) and self.job_worker.running:
            event.ignore()
            self.statusBar().showMessage("Finishing the active background task safely before closing…")
            if not self._close_after_jobs:
                self._close_after_jobs = True
                self.job_worker.stop(timeout=0)
                self.shutdown_timer.start()
            return
        if getattr(self, "live_capture", None) and self.live_capture.running:
            self.live_capture.stop(timeout=10.0)
        if getattr(self, "moment_export_worker", None) and self.moment_export_worker.isRunning():
            event.ignore()
            self.statusBar().showMessage("Finishing the saved-moment export before closing…")
            self.moment_export_worker.finished.connect(self.close)
            return
        if getattr(self, "folder_watcher", None):
            self.folder_watcher.stop(timeout=5.0)
        if getattr(self, "job_refresh_timer", None):
            self.job_refresh_timer.stop()
        if getattr(self, "job_worker", None):
            self.job_worker.stop(timeout=3.0)
        super().closeEvent(event)

    def _daily_batch_ready(self, items, vod_id=None, job_id=None):
        if job_id is not None:
            self.job_queue.complete(job_id, f"Rendered {len(items)} clip(s); awaiting approval.")
        if vod_id is not None:
            self.db.record_processing(vod_id, "daily_clip_pipeline", "completed",
                                      f"Rendered {len(items)} clip(s); all remain approval-gated.")
        self.statusBar().clearMessage()
        self.refresh_publish_queue()
        self.refresh_clip_library()
        lines=[f"Queue #{item['queue_id']}: {item['start_seconds']:.0f}s–{item['end_seconds']:.0f}s · score {item['score']:.0f}/100" for item in items]
        QMessageBox.information(self,"Daily clips ready",
            "VODRIFT rendered two vertical clips and added them to today's schedule. Both require your approval before publishing.\n\n"+"\n".join(lines))

    def _daily_batch_failed(self, message, vod_id=None, job_id=None):
        if job_id is not None:
            self.job_queue.fail(job_id, message)
        if vod_id is not None:
            self.db.record_processing(vod_id, "daily_clip_pipeline", "failed", message)
        self.statusBar().clearMessage()
        QMessageBox.warning(self,"Daily clip pipeline failed",message)

    def _highlights_ready(self, source: Path, results, vod_id=None):
        self.statusBar().clearMessage()
        report = Path(self.settings.get("output_directory", str(Path.home()/"Videos"/"VODRIFT"))) / (source.stem + "_highlights.json")
        try:
            save_highlights(results, report)
        except OSError as exc:
            self._highlights_failed(f"Could not save analysis: {exc}", vod_id)
            return
        if vod_id is not None:
            self.db.record_processing(vod_id, "audio_highlight_analysis", "completed",
                                      f"Found {len(results)} audio-based candidate(s).")
        if not results:
            QMessageBox.information(self, "Analysis complete", "No clear audio activity spikes were found. Try a recording with game/chat audio.")
            return
        lines = [
            f"{item['start_seconds']:.0f}s–{item['end_seconds']:.0f}s  |  Score {item['score']:.0f}/100  |  {item['reason']}"
            for item in results
        ]
        QMessageBox.information(self, "Potential highlights", "Review these suggested moments:\n\n" + "\n".join(lines) + f"\n\nReport saved to:\n{report}")

    def _highlights_failed(self, message: str, vod_id=None):
        if vod_id is not None:
            self.db.record_processing(vod_id, "audio_highlight_analysis", "failed", message)
        self.statusBar().clearMessage()
        QMessageBox.warning(self, "Highlight analysis failed", message)

    def _start_clip_render(self, kind: str, source: Path, destination: Path,
                           start: float, duration: float, vod_id: int,
                           render_options: dict | None = None):
        label = "9:16 vertical clip" if kind in {"vertical", "layered_vertical"} else "clip"
        try:
            payload = {
                "kind": kind,
                "vod_id": int(vod_id),
                "source": str(source),
                "destination": str(destination),
                "start_seconds": float(start),
                "duration_seconds": float(duration),
            }
            payload.update(render_options or {})
            job_id = self.job_queue.enqueue("manual_clip_render", payload)
        except (JobError, OSError, ValueError) as exc:
            QMessageBox.warning(self, "Could not queue render", str(exc))
            return
        self.clip_action_button.setEnabled(False)
        self.vertical_action_button.setEnabled(False)
        self.statusBar().showMessage(f"{label.title()} job #{job_id} queued. You can keep using VODRIFT.")
        self.refresh_job_table()

    def create_clip_from_selection(self):
        vod=self._selected_vod()
        if not vod:
            QMessageBox.information(self,"Select a VOD","Choose a local recording in the library first."); return
        if vod.get("source")!="local":
            self._get_twitch_recording(vod); return
        source=Path(vod["file_path"])
        if not source.is_file():
            QMessageBox.warning(self,"File not found","The local recording is no longer at its saved location."); return
        start,ok=QInputDialog.getDouble(self,"Clip start","Start time (seconds):",0,0,864000,2)
        if not ok:return
        duration,ok=QInputDialog.getDouble(self,"Clip duration","Clip length (seconds):",30,1,3600,2)
        if not ok:return
        try:
            validate_clip_range(start, duration, probe_duration(source))
        except ValueError as exc:
            QMessageBox.information(self, "Invalid clip range", str(exc))
            return
        folder=Path(self.settings.get("output_directory",str(Path.home()/"Videos"/"VODRIFT")))
        safe=re.sub(r"[^A-Za-z0-9_-]+","_",source.stem).strip("_") or "vod"
        destination=unique_output_path(folder/f"{safe}_clip_{int(start)}s.mp4")
        self._start_clip_render("clip", source, destination, start, duration, vod["id"])

    def create_vertical_clip_from_selection(self):
        vod=self._selected_vod()
        if not vod:
            QMessageBox.information(self,"Select a VOD","Choose a local recording in the library first."); return
        if vod.get("source")!="local":
            self._get_twitch_recording(vod); return
        source=Path(vod["file_path"])
        if not source.is_file():
            QMessageBox.warning(self,"File not found","The local recording is no longer at its saved location."); return
        mode,ok=QInputDialog.getItem(
            self,"Vertical layout","Choose your short-form layout:",
            ["Center-cropped gameplay","Gameplay + facecam overlay"],0,False)
        if not ok:return
        render_options={}
        kind="vertical"
        if mode=="Gameplay + facecam overlay":
            facecam,_=QFileDialog.getOpenFileName(
                self,"Choose separate facecam recording",str(source.parent),
                "Video files ("+" ".join("*"+x for x in sorted(VIDEO_SUFFIXES))+")")
            if not facecam:return
            facecam_path=Path(facecam)
            if not facecam_path.is_file():
                QMessageBox.warning(self,"Facecam file not found","Choose an existing facecam recording."); return
            layout,ok=QInputDialog.getItem(
                self,"Facecam layout","Choose the facecam placement:",
                ["Floating overlay","Split screen"],0,False)
            if not ok:return
            background,ok=QInputDialog.getItem(
                self,"Background style","Choose the vertical background:",
                ["Blurred gameplay","Solid black","Zoomed gameplay"],0,False)
            if not ok:return
            kind="layered_vertical"
            render_options={
                "facecam":str(facecam_path),
                "layout":"floating" if layout=="Floating overlay" else "split",
                "background":{"Blurred gameplay":"blur","Solid black":"solid","Zoomed gameplay":"zoom"}[background],
            }
        start,ok=QInputDialog.getDouble(self,"Vertical clip start","Start time (seconds):",0,0,864000,2)
        if not ok:return
        duration,ok=QInputDialog.getDouble(self,"Vertical clip duration","Clip length (seconds):",30,1,300,2)
        if not ok:return
        try:
            validate_clip_range(start, duration, probe_duration(source))
            if kind=="layered_vertical":
                validate_clip_range(start, duration, probe_duration(Path(render_options["facecam"])))
        except ValueError as exc:
            QMessageBox.information(self, "Invalid clip range", str(exc))
            return
        folder=Path(self.settings.get("output_directory",str(Path.home()/"Videos"/"VODRIFT")))
        safe=re.sub(r"[^A-Za-z0-9_-]+","_",source.stem).strip("_") or "vod"
        suffix="facecam" if kind=="layered_vertical" else "vertical"
        destination=unique_output_path(folder/f"{safe}_{suffix}_{int(start)}s.mp4")
        self._start_clip_render(kind, source, destination, start, duration, vod["id"], render_options)

    def refresh_clip_library(self):
        if not hasattr(self,"clip_table"):return
        folder=Path(self.settings.get("output_directory",str(Path.home()/"Videos"/"VODRIFT")))
        files=sorted(
            [*folder.glob("*_clip_*.mp4"), *folder.glob("*_vertical_*.mp4"), *folder.glob("*_facecam_*.mp4")],
            key=lambda p:p.stat().st_mtime,
            reverse=True,
        ) if folder.exists() else []
        self.exports_empty.setVisible(not files)
        self.clip_table.setVisible(bool(files))
        self.clip_table.setRowCount(len(files))
        for i,path in enumerate(files[:100]):
            self.clip_table.setItem(i,0,QTableWidgetItem(path.name))
            self.clip_table.setItem(i,1,QTableWidgetItem(self._size(path.stat().st_size)))
            self.clip_table.setItem(i,2,QTableWidgetItem(str(path)))

    def connect_twitch(self):
        client_id=self.twitch_client_id.text().strip()
        if not client_id:
            QMessageBox.information(self,"Twitch Client ID","Create a Twitch Developer app and paste its Client ID here."); return
        self.settings["twitch_client_id"]=client_id; save_settings(self.settings)
        try:
            self.twitch_auth=TwitchAuth(client_id)
            url=self.twitch_auth.begin()
            webbrowser.open(url)
            self.twitch_status.setText("Waiting for Twitch authorization in your browser…")
            self.auth_timer.start()
        except TwitchError as exc:QMessageBox.warning(self,"Twitch connection failed",str(exc))

    def _poll_twitch_auth(self):
        if not self.twitch_auth:return
        try:
            tokens=self.twitch_auth.finish_if_ready()
            if tokens:
                save_tokens(tokens); self.auth_timer.stop(); self.twitch_auth=None
                self.refresh_twitch_status()
                QMessageBox.information(self,"Twitch connected","Your Twitch account is connected securely.")
                self.fetch_twitch_vods()
        except TwitchError as exc:
            self.auth_timer.stop(); self.twitch_auth=None
            QMessageBox.warning(self,"Twitch authorization failed",str(exc))

    def refresh_twitch_status(self):
        access,_=load_tokens()
        if access:
            self.twitch_status.setText("Connected — ready to fetch your archived VODs.")
        elif getattr(self, "twitch_client_id_preconfigured", False):
            self.twitch_status.setText("Not connected. Connect your Twitch account to get started.")
        else:
            self.twitch_status.setText("Not connected. Add your Twitch Client ID, then connect.")
        self.twitch_connect.setEnabled(not bool(access)); self.twitch_disconnect.setEnabled(bool(access))

    def disconnect_twitch(self):
        if self.twitch_download_worker and self.twitch_download_worker.isRunning():
            QMessageBox.information(self, "Download running", "Cancel the active download before disconnecting.")
            return
        if self.twitch_vod_worker and self.twitch_vod_worker.isRunning():
            QMessageBox.information(self, "Twitch request running", "Disconnect after the current refresh finishes.")
            return
        self.auto_twitch_checkbox.setChecked(False)
        self._auto_attempted_ids.clear()
        clear_tokens(); self.twitch_vods=[]; self.twitch_table.setRowCount(0); self.refresh_twitch_status(); self.refresh_overview()

    def _toggle_auto_twitch(self, enabled):
        if enabled:
            answer = QMessageBox.question(self, "Enable experimental automation",
                "Download your own newest public Twitch archive, using an unofficial downloader where permitted, and automatically prepare two clips for approval? Downloads may use up to 20 GiB each. Nothing is published without approval.")
            if answer != QMessageBox.StandardButton.Yes:
                self.auto_twitch_checkbox.blockSignals(True)
                self.auto_twitch_checkbox.setChecked(False)
                self.auto_twitch_checkbox.blockSignals(False)
                return
        self.settings["auto_twitch_enabled"] = bool(enabled)
        save_settings(self.settings)
        if enabled:
            self._auto_attempted_ids.clear()
            self._tick_auto_twitch()

    def _tick_auto_twitch(self):
        if not self.settings.get("auto_twitch_enabled", False) or not load_tokens()[0]:
            return
        if not media_tools_ready():
            self.twitch_status.setText('Automatic acquisition paused: install FFmpeg / FFprobe.')
            return
        if any(worker and worker.isRunning() for worker in (self.twitch_download_worker, self.twitch_vod_worker)):
            return
        if self.job_queue.list_jobs(("queued", "running")):
            return
        self.fetch_twitch_vods(automatic=True)

    def fetch_twitch_vods(self, *, automatic=False):
        client_id=self.twitch_client_id.text().strip()
        if not client_id:
            QMessageBox.information(self,"Client ID required","Enter the Twitch Client ID in the box above."); return
        if self.twitch_vod_worker and self.twitch_vod_worker.isRunning():
            return
        self._automatic_fetch = automatic
        self.settings["twitch_client_id"]=client_id
        save_settings(self.settings)
        self.twitch_refresh.setEnabled(False)
        self.twitch_status.setText("Contacting Twitch and loading archived VODs…")
        self.twitch_vod_worker=TwitchVodWorker(client_id, completed_only=automatic)
        self.twitch_vod_worker.finished_vods.connect(self._twitch_vods_ready)
        self.twitch_vod_worker.failed_vods.connect(self._twitch_vods_failed)
        self.twitch_vod_worker.start()

    def _twitch_vods_ready(self, vods):
        self.twitch_vods=vods
        try:
            for vod in self.twitch_vods:
                self.db.add_twitch_vod(vod)
            self.refresh_library()
            self.refresh_overview()
            self.twitch_table.setRowCount(len(self.twitch_vods))
            for i,vod in enumerate(self.twitch_vods):
                values=[vod.get("title","Untitled"),vod.get("created_at",""),
                        vod.get("duration",""),str(vod.get("view_count",0))]
                for j,value in enumerate(values):
                    cell=QTableWidgetItem(str(value))
                    if j==0:
                        cell.setData(Qt.ItemDataRole.UserRole,vod.get("id"))
                    self.twitch_table.setItem(i,j,cell)
            self.twitch_status.setText(f"Loaded {len(self.twitch_vods)} archived Twitch VOD(s) (up to the latest 100).")
            if self._automatic_fetch and self.settings.get("auto_twitch_enabled", False):
                candidates = [v for v in vods if v.get("viewable") == "public" and v.get("type") == "archive"]
                if candidates:
                    latest = max(candidates, key=lambda v: v.get("created_at", ""))
                    item = self.db.get_vod(self.db.add_twitch_vod(latest))
                    external_id = str(latest["id"])
                    if item and item.get("source") == "local" and Path(item["file_path"]).is_file():
                        if external_id not in self._auto_attempted_ids:
                            self._auto_attempted_ids.add(external_id)
                            self._queue_daily_batch(item, automatic=True)
                    elif item and external_id not in self._auto_attempted_ids:
                        self._auto_attempted_ids.add(external_id)
                        self._start_twitch_download(item, automatic=True)
        except Exception as exc:
            self.twitch_status.setText("Twitch refresh or automatic clip preparation needs attention: " + str(exc))
            if not self._automatic_fetch:
                QMessageBox.warning(self,"Could not save Twitch VODs",str(exc))
        finally:
            self.twitch_refresh.setEnabled(True)

    def _twitch_vods_failed(self, message: str):
        self.twitch_refresh.setEnabled(True)
        self.twitch_status.setText("Could not load Twitch VODs: " + message)
        if not self._automatic_fetch:
            QMessageBox.warning(self,"Could not load Twitch VODs",message)

    def _selected_twitch_items(self):
        indexes={x.row() for x in self.twitch_table.selectionModel().selectedRows()}
        return [self.twitch_vods[i] for i in sorted(indexes) if i<len(self.twitch_vods)]

    def add_selected_twitch_vods(self):
        selected=self._selected_twitch_items()
        if not selected:
            QMessageBox.information(self,"Select Twitch VODs","Select one or more rows first."); return
        for vod in selected:self.db.add_twitch_vod(vod)
        self.refresh_library(); self.refresh_overview()
        QMessageBox.information(self,"VOD references added",f"Added {len(selected)} Twitch VOD reference(s) to your library. Twitch metadata is saved; local video files are still needed for clipping.")

    def open_selected_twitch(self):
        selected=self._selected_twitch_items()
        if not selected:
            QMessageBox.information(self,"Select a Twitch VOD","Select a VOD row first."); return
        QDesktopServices.openUrl(QUrl(selected[0].get("url","https://www.twitch.tv")))

    def refresh_hardware(self):
        self.hardware=detect_hardware()
        if not hasattr(self,"hardware_layout"):return
        while self.hardware_layout.rowCount():self.hardware_layout.removeRow(0)
        data=[("Operating system",self.hardware.get("os")),("Processor",self.hardware.get("cpu")),
              ("Logical cores",self.hardware.get("logical_cores")),("Memory",f'{self.hardware.get("ram_gb")} GB'),
              ("NVIDIA GPU",self.hardware.get("gpu") or "Not detected (CPU mode available)"),
              ("Suggested profile",recommended_profile(self.hardware))]
        for label,value in data:self.hardware_layout.addRow(label,QLabel(str(value)))

    def choose_output(self):
        folder=QFileDialog.getExistingDirectory(self,"Choose output folder",self.output_edit.text())
        if folder:self.output_edit.setText(folder)

    def check_for_updates(self):
        if self.update_worker and self.update_worker.isRunning():
            return
        self.update_button.setEnabled(False)
        self.update_status.setText("Checking GitHub Releases…")
        self.update_worker = UpdateCheckWorker(self)
        self.update_worker.update_ready.connect(self._update_check_ready)
        self.update_worker.failed.connect(self._update_check_failed)
        self.update_worker.finished.connect(lambda: self.update_button.setEnabled(True))
        self.update_worker.start()

    def _update_check_ready(self, update):
        if update is None:
            self.update_status.setText(f"VODRIFT {CURRENT_VERSION} is up to date.")
            QMessageBox.information(self, "No updates available",
                                    "You're running the latest published VODRIFT release.")
            return
        self.update_status.setText(f"Update available: {update.version}")
        answer = QMessageBox.question(
            self, "VODRIFT update available",
            f"Version {update.version} is available. Download and install it now?\n\n"
            "VODRIFT will close during installation and reopen when the update finishes.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.Yes,
        )
        if answer != QMessageBox.StandardButton.Yes:
            self.update_status.setText(f"Update {update.version} is available when you're ready.")
            return
        self.update_button.setEnabled(False)
        self.update_status.setText(f"Downloading and verifying VODRIFT {update.version}…")
        self.update_stage_worker = UpdateStageWorker(update, self)
        self.update_stage_worker.staged.connect(self._update_staged)
        self.update_stage_worker.failed.connect(self._update_stage_failed)
        self.update_stage_worker.finished.connect(
            lambda: self.update_button.setEnabled(True)
        )
        self.update_stage_worker.start()

    def _update_staged(self, launcher):
        self.update_status.setText("Update verified. Restarting VODRIFT…")
        try:
            launch_staged_update(launcher)
            QApplication.quit()
        except UpdateError as exc:
            self.update_status.setText("Could not launch the installer.")
            QMessageBox.warning(self, "VODRIFT update", str(exc))

    def _update_stage_failed(self, message):
        self.update_status.setText("Update download or verification failed.")
        QMessageBox.warning(self, "VODRIFT update", message)

    def _update_check_failed(self, message):
        self.update_status.setText("Update check failed.")
        QMessageBox.warning(self, "VODRIFT update", message)

    def choose_watched_folder(self):
        folder=QFileDialog.getExistingDirectory(self,"Choose a recording folder",str(Path.home() / "Videos"))
        if not folder:
            return
        current=[item.strip() for item in self.watch_folders_edit.text().split(";") if item.strip()]
        if folder not in current:
            current.append(folder)
        self.watch_folders_edit.setText("; ".join(current))

    def _configure_folder_watcher(self):
        if self.folder_watcher:
            self.folder_watcher.stop(timeout=2.0)
            self.folder_watcher=None
        folders=self.settings.get("watched_folders",[])
        enabled=bool(self.settings.get("watch_folders_enabled",False))
        if not enabled or not folders:
            if hasattr(self,"watch_status"):
                self.watch_status.setText("Folder monitoring is disabled or no folders are configured.")
            return
        self.folder_watcher=FolderWatcher(
            self.db, folders, interval_seconds=int(self.settings.get("folder_watch_interval_seconds",60)),
            on_scan=lambda result: self.folder_watcher_signals.scanned.emit(result),
            on_error=lambda path, exc: self.folder_watcher_signals.error.emit(f"{path}: {exc}"),
        )
        self.folder_watcher.start(scan_immediately=True)
        if hasattr(self,"watch_status"):
            self.watch_status.setText(f"Monitoring {len(folders)} folder(s); checking every {self.settings.get('folder_watch_interval_seconds',60)} seconds.")

    def _on_watched_folders_scanned(self, result):
        added=sum(len(ids) for ids in result.values())
        if added:
            self.refresh_library()
            self.refresh_overview()
            self.statusBar().showMessage(f"Watched folders found {added} new or updated recording(s).",7000)
        if hasattr(self,"watch_status"):
            self.watch_status.setText(f"Last scan checked {len(result)} folder(s); {added} recording(s) imported/updated.")

    def _on_watched_folder_error(self, message):
        if hasattr(self,"watch_status"):
            self.watch_status.setText("A watched folder could not be scanned. Check its path and permissions.")
        self.statusBar().showMessage(f"Folder watcher: {message}",10000)

    def save_preferences(self):
        self.settings["theme"]=self.theme_combo.currentText()
        self._apply_theme(self.settings["theme"])
        self.settings["profile"]=self.profile_combo.currentText()
        self.settings["output_directory"]=self.output_edit.text().strip()
        self.settings["use_speech_ai"]=self.speech_ai_checkbox.isChecked()
        self.settings["use_visual_analysis"]=self.visual_ai_checkbox.isChecked()
        self.settings["use_scene_detection"]=self.scene_ai_checkbox.isChecked()
        self.settings["watch_folders_enabled"]=self.watch_folders_checkbox.isChecked()
        self.settings["watched_folders"]=[item.strip() for item in self.watch_folders_edit.text().split(";") if item.strip()]
        save_settings(self.settings)
        self._configure_folder_watcher()
        self.stat_profile.value_label.setText(self.settings["profile"])
        QMessageBox.information(self,"Settings saved","Your VODRIFT settings have been saved.")

def main():
    app=QApplication(sys.argv); app.setApplicationName("VODRIFT Studio")
    window=MainWindow(); window.show(); return app.exec()

if __name__=="__main__":raise SystemExit(main())
