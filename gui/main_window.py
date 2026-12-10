"""Main Desktop Window for HeadMouseAI Application."""

from __future__ import annotations

import ctypes
import time
from typing import Optional

from PySide6.QtCore import QTimer, Qt, Slot
from PySide6.QtGui import QCloseEvent, QIcon, QKeyEvent, QKeySequence, QPixmap, QShortcut
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QStatusBar,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from config.settings import AppSettings, get_settings
from core.input_coordinator import InputOwnershipCoordinator
from gui.dialogs.calibration_wizard import CalibrationWizard
from gui.styles import (
    CLAYMORPHISM_THEME_QSS,
    CLAY_BORDER,
    CLAY_BORDER_BOTTOM,
    CLAY_CANVAS,
    CLAY_SURFACE,
    CLAY_TEXT_PRIMARY,
    CLAY_TEXT_SECONDARY,
    get_badge_stylesheet,
)
from gui.widgets.control_bar import ControlBarWidget
from gui.widgets.ai_cursor_widget import AICursorWidget
from gui.widgets.settings_tab import SettingsTabWidget
from gui.widgets.telemetry_cards import StatusBadge, TelemetryCardsWidget
from gui.widgets.video_widget import VideoWidget
from gui.widgets.voice_control_widget import VoiceControlWidget
from gui.floating_panel import FloatingControlPanel
from gui.worker import VisionWorker
from utils.logger import logger
from utils.resource import get_icon_path
from voice_engine.command_registry import AccessibilityCommand
from voice_engine.keyboard_controller import KeyboardActionController
from voice_engine.text_injector import TextInjector
from voice_engine.voice_worker import VoiceWorker

VK_F8 = 0x77
VK_F9 = 0x78


def is_windows_key_pressed(vk: int) -> bool:
    """Check hardware key state via user32 GetAsyncKeyState on Windows."""
    try:
        if hasattr(ctypes, "windll") and hasattr(ctypes.windll, "user32"):
            u32 = ctypes.windll.user32
            u32.GetAsyncKeyState.restype = ctypes.c_short
            return bool(u32.GetAsyncKeyState(vk) & 0x8000)
    except Exception:
        pass
    return False


class StatusCard(QFrame):
    """Claymorphism 3D status card with tactile depth and state-aware tinting."""

    def __init__(
        self, title: str, initial_status: str, initial_state: str = "NORMAL", parent: Optional[QWidget] = None
    ) -> None:
        super().__init__(parent)
        self.setObjectName("status_card")
        self._title_text = title

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(4)

        self.lbl_title = QLabel(title)
        layout.addWidget(self.lbl_title)

        self.lbl_status = QLabel(initial_status)
        layout.addWidget(self.lbl_status)

        self.set_status(initial_status, initial_state)

    def set_status(self, text: str, state: str = "NORMAL") -> None:
        self.lbl_status.setText(text)
        state_u = state.upper()
        if state_u in ("OK", "ACTIVE", "CONNECTED", "ENABLED", "COMPLETE", "CALIBRATED"):
            self.setStyleSheet(
                "QFrame#status_card { background-color: #ECFDF5; border: 1px solid #A7F3D0; border-bottom: 3px solid #86EFAC; border-radius: 12px; }"
                "QFrame#status_card:hover { border-color: #6EE7B7; border-bottom: 3px solid #34D399; }"
            )
            self.lbl_title.setStyleSheet("font-size: 11px; font-weight: 700; color: #065F46; letter-spacing: 0.3px;")
            self.lbl_status.setStyleSheet("font-size: 14px; font-weight: 800; color: #047857;")
        elif state_u in ("WARNING", "SEARCHING", "PENDING", "CALIBRATING", "PAUSED"):
            self.setStyleSheet(
                "QFrame#status_card { background-color: #FFFBEB; border: 1px solid #FDE68A; border-bottom: 3px solid #FCD34D; border-radius: 12px; }"
                "QFrame#status_card:hover { border-color: #FCD34D; border-bottom: 3px solid #F59E0B; }"
            )
            self.lbl_title.setStyleSheet("font-size: 11px; font-weight: 700; color: #92400E; letter-spacing: 0.3px;")
            self.lbl_status.setStyleSheet("font-size: 14px; font-weight: 800; color: #B45309;")
        elif state_u in ("ERROR", "STOPPED", "OFFLINE", "EMERGENCY"):
            self.setStyleSheet(
                "QFrame#status_card { background-color: #FEF2F2; border: 1px solid #FECACA; border-bottom: 3px solid #FCA5A5; border-radius: 12px; }"
                "QFrame#status_card:hover { border-color: #FCA5A5; border-bottom: 3px solid #EF4444; }"
            )
            self.lbl_title.setStyleSheet("font-size: 11px; font-weight: 700; color: #991B1B; letter-spacing: 0.3px;")
            self.lbl_status.setStyleSheet("font-size: 14px; font-weight: 800; color: #DC2626;")
        else:
            self.setStyleSheet(
                "QFrame#status_card { background-color: #FFFFFF; border: 1px solid #DFE4F0; border-bottom: 3px solid #D0D7E7; border-radius: 12px; }"
                "QFrame#status_card:hover { border-color: #CBD5E1; border-bottom: 3px solid #94A3B8; }"
            )
            self.lbl_title.setStyleSheet("font-size: 11px; font-weight: 700; color: #5B6275; letter-spacing: 0.3px;")
            self.lbl_status.setStyleSheet("font-size: 14px; font-weight: 800; color: #1E2229;")


class MainWindow(QMainWindow):
    """Primary application desktop window featuring a clean Claymorphism 3D interface."""

    def __init__(self, settings: Optional[AppSettings] = None) -> None:
        super().__init__()
        self.settings: AppSettings = settings if settings is not None else get_settings()

        self.setWindowTitle("HeadMouseAI — Hands-Free Vision Mouse & Accessibility Control")
        self.resize(1240, 820)
        self.setMinimumSize(960, 680)

        # Set Window Icon with full multi-resolution support
        app_icon = QIcon()
        ico_path = get_icon_path("app_icon.ico")
        png_path = get_icon_path("app_icon.png")
        if ico_path.is_file():
            app_icon.addFile(str(ico_path))
        if png_path.is_file():
            app_icon.addFile(str(png_path))
        if not app_icon.isNull():
            self.setWindowIcon(app_icon)

        self.setStyleSheet(CLAYMORPHISM_THEME_QSS)

        # Subsystems
        self.worker: Optional[VisionWorker] = None
        self.voice_worker: Optional[VoiceWorker] = None
        self.text_injector: Optional[TextInjector] = None
        self.ai_cursor_widget: Optional[AICursorWidget] = None
        self.keyboard_controller: KeyboardActionController = KeyboardActionController()
        self.input_coordinator: Optional[InputOwnershipCoordinator] = None
        self.floating_panel: Optional[FloatingControlPanel] = None
        self._browser_agent_dialog: Optional[QWidget] = None
        self._prev_f8: bool = False
        self._prev_f9: bool = False
        self._last_f8_trigger_time: float = 0.0
        self._last_f9_trigger_time: float = 0.0
        self._calib_dialog: Optional[CalibrationWizard] = None
        self._diagnostics_visible: bool = False
        self._is_closing: bool = False
        self._welcome_timer: Optional[QTimer] = None

        self._init_ui()
        self._init_worker()
        self._init_hotkeys()

        # Check for first launch onboarding guide (stoppable single-shot timer)
        if not getattr(self.settings.gui, "first_launch_done", False):
            self._welcome_timer = QTimer(self)
            self._welcome_timer.setSingleShot(True)
            self._welcome_timer.timeout.connect(self._show_first_launch_welcome)
            self._welcome_timer.start(400)

    def _init_ui(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        main_layout = QVBoxLayout(central)
        main_layout.setContentsMargins(14, 8, 14, 8)
        main_layout.setSpacing(8)

        # ---------------- Top Header ---------------- #
        hdr = QWidget()
        hdr.setObjectName("header_widget")
        hdr_layout = QHBoxLayout(hdr)
        hdr_layout.setContentsMargins(12, 8, 12, 8)
        hdr_layout.setSpacing(6)

        # Brand Icon
        lbl_logo = QLabel()
        icon_path = get_icon_path("app_icon.png")
        if icon_path.is_file():
            pix = QPixmap(str(icon_path)).scaled(
                32, 32, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation
            )
            lbl_logo.setPixmap(pix)
            lbl_logo.setFixedSize(32, 32)
            hdr_layout.addWidget(lbl_logo)

        title_box = QVBoxLayout()
        title_box.setSpacing(1)
        lbl_brand = QLabel("HEADMOUSE AI")
        lbl_brand.setStyleSheet("font-size: 18px; font-weight: 800; color: #1E2229; letter-spacing: 0.5px;")
        title_box.addWidget(lbl_brand)

        lbl_subtitle = QLabel("Hands-Free Vision Mouse • Facial Gestures • Accessibility Control")
        lbl_subtitle.setStyleSheet("font-size: 11px; color: #5B6275; font-weight: 600;")
        lbl_subtitle.setMinimumWidth(0)
        from PySide6.QtWidgets import QSizePolicy
        lbl_subtitle.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        title_box.addWidget(lbl_subtitle)
        hdr_layout.addLayout(title_box, 1)

        # Quick-Trigger Button for Always-On-Top Floating HUD Panel
        self.btn_header_hud = QPushButton("✦ Floating HUD")
        self.btn_header_hud.setToolTip("Toggle Always-On-Top Accessible Floating HUD Panel")
        self.btn_header_hud.setFixedHeight(30)
        self.btn_header_hud.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_header_hud.setStyleSheet("""
            QPushButton {
                background-color: #EEF2FF;
                color: #4338CA;
                border: 1px solid #C7D2FE;
                border-bottom: 2px solid #A5B4FC;
                border-radius: 8px;
                padding: 4px 10px;
                font-size: 11px;
                font-weight: 700;
                letter-spacing: 0.2px;
            }
            QPushButton:hover {
                background-color: #E0E7FF;
                border-color: #818CF8;
            }
            QPushButton:pressed {
                border-bottom: 1px solid #818CF8;
                margin-top: 2px;
            }
        """)
        self.btn_header_hud.clicked.connect(self._toggle_floating_panel_visibility)
        hdr_layout.addWidget(self.btn_header_hud)

        # Quick-Trigger Button for Isolated Browser Agent Panel
        self.btn_header_browser_agent = QPushButton("🌐 Browser Agent")
        self.btn_header_browser_agent.setToolTip("Open Isolated Browser Agent Automation Panel")
        self.btn_header_browser_agent.setFixedHeight(30)
        self.btn_header_browser_agent.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_header_browser_agent.setStyleSheet("""
            QPushButton {
                background-color: #F8FAFC;
                color: #1E2229;
                border: 1px solid #DFE4F0;
                border-bottom: 2px solid #CBD5E1;
                border-radius: 8px;
                padding: 4px 10px;
                font-size: 11px;
                font-weight: 700;
                letter-spacing: 0.2px;
            }
            QPushButton:hover {
                background-color: #EEF2FF;
                border-color: #A5B4FC;
                color: #4338CA;
            }
            QPushButton:pressed {
                border-bottom: 1px solid #A5B4FC;
                margin-top: 2px;
            }
        """)
        self.btn_header_browser_agent.clicked.connect(self._toggle_browser_agent_dialog)
        hdr_layout.addWidget(self.btn_header_browser_agent)

        # Quick Status Pills in Header
        self.hdr_badge_camera = StatusBadge("OFFLINE")
        self.hdr_badge_camera.setFixedWidth(78)
        hdr_layout.addWidget(self.hdr_badge_camera)

        self.hdr_badge_tracking = StatusBadge("STOPPED")
        self.hdr_badge_tracking.setFixedWidth(78)
        hdr_layout.addWidget(self.hdr_badge_tracking)

        self.hdr_badge_mouse = StatusBadge("MANUAL")
        self.hdr_badge_mouse.setFixedWidth(84)
        hdr_layout.addWidget(self.hdr_badge_mouse)

        self.hdr_badge_voice = StatusBadge("VOICE: IDLE")
        self.hdr_badge_voice.setFixedWidth(92)
        hdr_layout.addWidget(self.hdr_badge_voice)

        main_layout.addWidget(hdr)

        # ---------------- Tabbed Navigation (3-Tab Architecture) ---------------- #
        # Exactly: Dashboard | Head Mouse | Settings
        self.tabs = QTabWidget()
        self.tabs.currentChanged.connect(self._on_tab_changed)

        # Tab 0: Dashboard
        tab_dash = self._create_dashboard_tab()
        self.tabs.addTab(tab_dash, "Dashboard")

        # Tab 1: Head Mouse
        tab_headmouse = self._create_headmouse_tab()
        self.tabs.addTab(tab_headmouse, "Head Mouse")

        # Tab 2: Settings
        self.settings_tab = SettingsTabWidget(self.settings)
        self.settings_tab.sig_settings_changed.connect(self._on_settings_changed)
        self.settings_tab.sig_camera_changed.connect(self._on_camera_changed)
        self.settings_tab.sig_toggle_mesh.connect(self._on_toggle_mesh)
        self.settings_tab.sig_toggle_cursor.connect(self._on_toggle_cursor)
        self.settings_tab.sig_run_wizard.connect(self._on_calibrate_requested)
        self.settings_tab.sig_voice_mic_changed.connect(self._on_voice_mic_changed)
        self.settings_tab.sig_voice_model_changed.connect(self._on_voice_model_changed)
        self.settings_tab.sig_voice_lang_changed.connect(self._on_voice_lang_changed)
        self.settings_tab.sig_voice_enabled_changed.connect(self._on_voice_enabled_changed)
        self.settings_tab.sig_voice_threshold_changed.connect(self._on_voice_threshold_changed)
        self.settings_tab.sig_groq_key_changed.connect(self._on_groq_key_changed)
        self.settings_tab.sig_stt_mode_changed.connect(self._on_stt_mode_changed)
        self.tabs.addTab(self.settings_tab, "Settings")

        main_layout.addWidget(self.tabs, 1)

        # ---------------- Status Bar ---------------- #
        self.status_bar = QStatusBar()
        self.setStatusBar(self.status_bar)
        self.lbl_status = QLabel("HeadMouseAI Ready | Real Mouse: DISABLED (Press F8 to enable) | F9: Emergency Stop")
        self.lbl_status.setStyleSheet("color: #5B6275; font-weight: 600;")
        self.status_bar.addWidget(self.lbl_status)

    def _create_dashboard_tab(self) -> QWidget:
        """Create clean minimalist Dashboard tab with dual mouse control, 4 status cards, and feature launchers."""
        container = QWidget()
        v_layout = QVBoxLayout(container)
        v_layout.setContentsMargins(14, 12, 14, 12)
        v_layout.setSpacing(14)

        # 1. Dual Mouse Input Ownership Selector Bar
        ownership_frame = QFrame()
        ownership_frame.setStyleSheet("""
            QFrame {
                background-color: #FFFFFF;
                border: 1px solid #DFE4F0;
                border-bottom: 2px solid #D0D7E7;
                border-radius: 10px;
                padding: 4px;
            }
        """)
        of_layout = QHBoxLayout(ownership_frame)
        of_layout.setContentsMargins(12, 6, 12, 6)
        of_layout.setSpacing(10)

        lbl_owner_title = QLabel("DUAL MOUSE CONTROL:")
        lbl_owner_title.setStyleSheet("font-size: 11px; font-weight: 800; color: #5B6275; letter-spacing: 0.5px;")
        of_layout.addWidget(lbl_owner_title)

        self.btn_mode_manual = QPushButton("🖐️ MANUAL")
        self.btn_mode_manual.setToolTip("Physical mouse and keyboard only")
        self.btn_mode_headmouse = QPushButton("👤 HEAD MOUSE (NOSE)")
        self.btn_mode_headmouse.setToolTip("Control cursor with face/nose movements and wink clicks")
        self.btn_mode_paused = QPushButton("⏸️ PAUSED")
        self.btn_mode_paused.setToolTip("Pause all automated inputs immediately")

        self._ownership_buttons = [
            ("MANUAL_MODE", self.btn_mode_manual),
            ("HEADMOUSE_MODE", self.btn_mode_headmouse),
            ("PAUSED_MODE", self.btn_mode_paused),
        ]

        for mode_key, btn in self._ownership_buttons:
            btn.setFixedHeight(30)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda checked=False, m=mode_key: self._set_input_mode(m))
            of_layout.addWidget(btn)

        of_layout.addStretch(1)
        v_layout.addWidget(ownership_frame)

        # 2. Status Panel (4 prominent status cards)
        panel_status = QHBoxLayout()
        panel_status.setSpacing(12)

        self.card_cam = StatusCard("Camera Stream", "Offline", "OFFLINE")
        panel_status.addWidget(self.card_cam)

        self.card_face = StatusCard("Face Detection", "Searching...", "WARNING")
        panel_status.addWidget(self.card_face)

        self.card_nose = StatusCard("Nose Tracking", "Idle", "NORMAL")
        panel_status.addWidget(self.card_nose)
        self.card_calib = self.card_nose  # Compatibility alias

        self.card_mouse = StatusCard("Active Control Mode", "MANUAL", "NORMAL")
        panel_status.addWidget(self.card_mouse)

        v_layout.addLayout(panel_status)

        # 3. Quick Access Feature Cards (3 tactile Claymorphism cards)
        features_row = QHBoxLayout()
        features_row.setSpacing(14)

        # Feature 1: Head Mouse
        card_hm = QFrame()
        card_hm.setStyleSheet("""
            QFrame {
                background-color: #FFFFFF;
                border: 1px solid #DFE4F0;
                border-bottom: 3px solid #D0D7E7;
                border-radius: 14px;
                padding: 16px;
            }
            QFrame:hover {
                border-color: #CBD5E1;
                border-bottom: 3px solid #94A3B8;
            }
        """)
        chm_layout = QVBoxLayout(card_hm)
        chm_layout.setSpacing(10)
        lbl_hm_title = QLabel("👤 Vision Head Mouse")
        lbl_hm_title.setStyleSheet("font-size: 15px; font-weight: 800; color: #1E2229;")
        chm_layout.addWidget(lbl_hm_title)
        lbl_hm_desc = QLabel(
            "Control the Windows cursor using MediaPipe nose-tip tracking, "
            "perform clicks with left/right eye winks, and scroll by smiling."
        )
        lbl_hm_desc.setWordWrap(True)
        lbl_hm_desc.setStyleSheet("color: #5B6275; font-size: 12px; line-height: 1.4;")
        chm_layout.addWidget(lbl_hm_desc)
        chm_layout.addStretch(1)

        btn_open_hm = QPushButton("Open Head Mouse Tab ▶")
        btn_open_hm.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_open_hm.setStyleSheet("""
            QPushButton {
                background-color: #6366F1; color: #FFFFFF;
                border: 1px solid #4F46E5; border-bottom: 3px solid #3730A3;
                border-radius: 8px; font-weight: 700; padding: 8px 14px;
            }
            QPushButton:hover { background-color: #4F46E5; }
            QPushButton:pressed { border-bottom: 1px solid #3730A3; margin-top: 2px; }
        """)
        btn_open_hm.clicked.connect(lambda: self.tabs.setCurrentIndex(1))
        chm_layout.addWidget(btn_open_hm)

        btn_toggle_mouse_dash = QPushButton("Toggle Mouse Control [F8]")
        btn_toggle_mouse_dash.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_toggle_mouse_dash.setStyleSheet("""
            QPushButton {
                background-color: #FFFFFF; color: #1E2229;
                border: 1px solid #DFE4F0; border-bottom: 3px solid #CBD5E1;
                border-radius: 8px; font-weight: 700; padding: 6px 14px;
            }
            QPushButton:hover { background-color: #F8FAFC; }
            QPushButton:pressed { border-bottom: 1px solid #CBD5E1; margin-top: 2px; }
        """)
        btn_toggle_mouse_dash.clicked.connect(self._on_toggle_real_mouse)
        chm_layout.addWidget(btn_toggle_mouse_dash)
        features_row.addWidget(card_hm, 1)

        # Feature 2: Neutral Calibration & Accessibility HUD
        card_calib = QFrame()
        card_calib.setStyleSheet("""
            QFrame {
                background-color: #FFFFFF;
                border: 1px solid #DFE4F0;
                border-bottom: 3px solid #D0D7E7;
                border-radius: 14px;
                padding: 16px;
            }
            QFrame:hover {
                border-color: #CBD5E1;
                border-bottom: 3px solid #94A3B8;
            }
        """)
        cc_layout = QVBoxLayout(card_calib)
        cc_layout.setSpacing(10)
        lbl_cc_title = QLabel("🎯 Calibration & Floating HUD")
        lbl_cc_title.setStyleSheet("font-size: 15px; font-weight: 800; color: #1E2229;")
        cc_layout.addWidget(lbl_cc_title)
        lbl_cc_desc = QLabel(
            "Recenter tracking coordinates to your resting neutral position at any time, "
            "or open the always-on-top draggable floating control panel for compact hands-free access."
        )
        lbl_cc_desc.setWordWrap(True)
        lbl_cc_desc.setStyleSheet("color: #5B6275; font-size: 12px; line-height: 1.4;")
        cc_layout.addWidget(lbl_cc_desc)
        cc_layout.addStretch(1)

        btn_recenter_dash = QPushButton("Recenter Tracking [R]")
        btn_recenter_dash.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_recenter_dash.setStyleSheet("""
            QPushButton {
                background-color: #FFFFFF; color: #1E2229;
                border: 1px solid #DFE4F0; border-bottom: 3px solid #CBD5E1;
                border-radius: 8px; font-weight: 700; padding: 8px 14px;
            }
            QPushButton:hover { background-color: #F8FAFC; }
            QPushButton:pressed { border-bottom: 1px solid #CBD5E1; margin-top: 2px; }
        """)
        btn_recenter_dash.clicked.connect(lambda: self._on_reset_requested(confirm=False))
        cc_layout.addWidget(btn_recenter_dash)

        btn_hud_dash = QPushButton("✦ Toggle Floating HUD")
        btn_hud_dash.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_hud_dash.setStyleSheet("""
            QPushButton {
                background-color: #EEF2FF; color: #4338CA;
                border: 1px solid #C7D2FE; border-bottom: 3px solid #A5B4FC;
                border-radius: 8px; font-weight: 700; padding: 6px 14px;
            }
            QPushButton:hover { background-color: #E0E7FF; }
            QPushButton:pressed { border-bottom: 1px solid #A5B4FC; margin-top: 2px; }
        """)
        btn_hud_dash.clicked.connect(self._toggle_floating_panel_visibility)
        cc_layout.addWidget(btn_hud_dash)
        features_row.addWidget(card_calib, 1)

        v_layout.addLayout(features_row)

        # 4. Expandable Diagnostics Section
        exp_header = QHBoxLayout()
        self.btn_toggle_diagnostics = QPushButton("▼ Show Live Diagnostics && Performance")
        self.btn_toggle_diagnostics.setFixedHeight(28)
        self.btn_toggle_diagnostics.setStyleSheet(
            "QPushButton { background-color: #FFFFFF; color: #5B6275; border: 1px solid #DFE4F0; "
            "border-bottom: 2px solid #CBD5E1; border-radius: 6px; font-size: 11px; font-weight: 700; padding: 2px 14px; }"
            "QPushButton:hover { background-color: #F8FAFC; color: #1E2229; }"
        )
        self.btn_toggle_diagnostics.clicked.connect(self._toggle_advanced_details)
        exp_header.addWidget(self.btn_toggle_diagnostics)
        exp_header.addStretch(1)
        v_layout.addLayout(exp_header)

        # Diagnostics Container (collapsed by default)
        self.diagnostics_container = QFrame()
        self.diagnostics_container.setStyleSheet(
            "QFrame { background-color: #FFFFFF; border: 1px solid #DFE4F0; border-bottom: 3px solid #D0D7E7; border-radius: 12px; padding: 10px; }"
        )
        diag_grid = QGridLayout(self.diagnostics_container)
        diag_grid.setContentsMargins(14, 10, 14, 10)
        diag_grid.setHorizontalSpacing(16)
        diag_grid.setVerticalSpacing(8)

        diag_grid.addWidget(self._make_diag_lbl("Pipeline FPS:"), 0, 0)
        self.lbl_dash_fps = QLabel("0.0 FPS")
        self.lbl_dash_fps.setStyleSheet("font-weight: 700; color: #2563EB; font-family: 'Consolas', monospace;")
        diag_grid.addWidget(self.lbl_dash_fps, 0, 1)

        diag_grid.addWidget(self._make_diag_lbl("Inference Latency:"), 0, 2)
        self.lbl_dash_inf = QLabel("0.0 ms")
        self.lbl_dash_inf.setStyleSheet("font-weight: 700; color: #059669; font-family: 'Consolas', monospace;")
        diag_grid.addWidget(self.lbl_dash_inf, 0, 3)

        diag_grid.addWidget(self._make_diag_lbl("Left Eye EAR:"), 1, 0)
        self.lbl_dash_lear = QLabel("0.00 [OPEN]")
        self.lbl_dash_lear.setStyleSheet("color: #1E2229; font-family: 'Consolas', monospace; font-weight: 700;")
        diag_grid.addWidget(self.lbl_dash_lear, 1, 1)

        diag_grid.addWidget(self._make_diag_lbl("Right Eye EAR:"), 1, 2)
        self.lbl_dash_rear = QLabel("0.00 [OPEN]")
        self.lbl_dash_rear.setStyleSheet("color: #1E2229; font-family: 'Consolas', monospace; font-weight: 700;")
        diag_grid.addWidget(self.lbl_dash_rear, 1, 3)

        diag_grid.addWidget(self._make_diag_lbl("System Load:"), 2, 0)
        self.lbl_dash_sys = QLabel("CPU: 0% | RAM: 0 MB")
        self.lbl_dash_sys.setStyleSheet("color: #5B6275; font-family: 'Consolas', monospace; font-weight: 600;")
        diag_grid.addWidget(self.lbl_dash_sys, 2, 1)

        diag_grid.addWidget(self._make_diag_lbl("Active Mode:"), 2, 2)
        self.lbl_dash_mode = QLabel("NORMAL")
        self.lbl_dash_mode.setStyleSheet("font-weight: 700; color: #1E2229;")
        diag_grid.addWidget(self.lbl_dash_mode, 2, 3)

        self.diagnostics_container.setVisible(False)
        v_layout.addWidget(self.diagnostics_container)
        v_layout.addStretch(1)

        # Wrap in clean, seamless scroll area so content adjusts cleanly at all sizes
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setStyleSheet("QScrollArea { border: none; background: transparent; }")
        scroll.setWidget(container)

        tab = QWidget()
        tab_layout = QVBoxLayout(tab)
        tab_layout.setContentsMargins(0, 0, 0, 0)
        tab_layout.addWidget(scroll)
        return tab

    def _create_headmouse_tab(self) -> QWidget:
        """Create dedicated Head Mouse tab with camera preview, controls, sliders, and full telemetry sidebar."""
        container = QWidget()
        v_layout = QVBoxLayout(container)
        v_layout.setContentsMargins(12, 10, 12, 10)
        v_layout.setSpacing(10)

        cols_layout = QHBoxLayout()
        cols_layout.setSpacing(14)

        # Left Column: Camera, Controls & HeadMouseAI settings
        left_col = QVBoxLayout()
        left_col.setSpacing(10)

        # Video Preview
        self.video_widget = VideoWidget()
        self.video_widget.setMinimumSize(380, 260)
        self.video_widget.setMaximumHeight(340)
        left_col.addWidget(self.video_widget)

        # Main Controls Bar
        self.control_bar = ControlBarWidget()
        self.control_bar.sig_start_requested.connect(self._on_start_tracking)
        self.control_bar.sig_stop_requested.connect(self._on_stop_tracking)
        self.control_bar.sig_mouse_toggle_requested.connect(self._on_toggle_real_mouse)
        self.control_bar.sig_emergency_requested.connect(self._on_emergency_stop)
        self.control_bar.sig_calibrate_requested.connect(self._on_calibrate_requested)
        self.control_bar.sig_reset_requested.connect(self._on_reset_requested)
        left_col.addWidget(self.control_bar)

        # HeadMouseAI Cursor Engine Card
        self.ai_cursor_widget = AICursorWidget(self.settings, self)
        self.ai_cursor_widget.sig_cursor_on.connect(self._on_ai_cursor_on)
        self.ai_cursor_widget.sig_cursor_off.connect(self._on_ai_cursor_off)
        self.ai_cursor_widget.sig_cursor_pause.connect(self._on_ai_cursor_pause)
        self.ai_cursor_widget.sig_cursor_resume.connect(self._on_ai_cursor_resume)
        self.ai_cursor_widget.sig_calibrate.connect(self._on_calibrate_requested)
        self.ai_cursor_widget.sig_recenter.connect(lambda: self._on_reset_requested(confirm=False))
        self.ai_cursor_widget.sig_open_settings.connect(lambda: self.tabs.setCurrentIndex(2))
        self.ai_cursor_widget.sig_sensitivity_changed.connect(self._on_cursor_sensitivity_changed)
        self.ai_cursor_widget.sig_smoothing_changed.connect(self._on_cursor_smoothing_changed)
        left_col.addWidget(self.ai_cursor_widget)

        # Voice Control Widget (Hands-free commands & dictation)
        self.voice_widget = VoiceControlWidget()
        self.voice_widget.sig_toggle_dictation.connect(self._on_toggle_dictation)
        self.voice_widget.sig_insert_text.connect(self._on_insert_dictation_text)
        self.voice_widget.sig_language_changed.connect(self._on_voice_lang_changed)
        self.voice_widget.set_language(getattr(self.settings.voice, "language", "en"))
        left_col.addWidget(self.voice_widget)

        left_col.addStretch(1)
        cols_layout.addLayout(left_col, 5)

        # Right Column: Full Telemetry Sidebar
        right_col = QVBoxLayout()
        right_col.setSpacing(10)

        self.telemetry_widget = TelemetryCardsWidget()
        self.telemetry_widget.setMinimumWidth(380)
        right_col.addWidget(self.telemetry_widget)
        right_col.addStretch(1)

        cols_layout.addLayout(right_col, 4)

        v_layout.addLayout(cols_layout)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidget(container)

        tab = QWidget()
        tab_layout = QVBoxLayout(tab)
        tab_layout.setContentsMargins(0, 0, 0, 0)
        tab_layout.addWidget(scroll)
        return tab

    def _make_diag_lbl(self, text: str) -> QLabel:
        lbl = QLabel(text)
        lbl.setStyleSheet("color: #5B6275; font-size: 11px; font-weight: 700;")
        return lbl

    def _toggle_advanced_details(self) -> None:
        """Toggle visibility of the Advanced Details section on the dashboard."""
        self._diagnostics_visible = not self._diagnostics_visible
        self.diagnostics_container.setVisible(self._diagnostics_visible)
        if self._diagnostics_visible:
            self.btn_toggle_diagnostics.setText("▲ Hide Advanced Details")
        else:
            self.btn_toggle_diagnostics.setText("▼ Show Advanced Details")

    def _on_tab_changed(self, index: int) -> None:
        """Handle tab change cleanly with zero visual artifacts or widget stacking."""
        pass

    def _show_first_launch_welcome(self) -> None:
        """Display first-launch welcome modal if not previously dismissed."""
        if getattr(self, "_is_closing", False) or not self.isVisible():
            return
        from gui.dialogs.welcome_dialog import WelcomeDialog

        dlg = WelcomeDialog(self.settings, self)
        dlg.sig_start_calibration.connect(self._on_calibrate_requested)
        dlg.exec()

    def _create_help_tab(self) -> QWidget:
        """Create clean structured SaaS interaction reference guide."""
        tab = QWidget()
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(16)

        title = QLabel("HeadMouseAI Hands-Free Gesture Guide")
        title.setStyleSheet("font-size: 18px; font-weight: 700; color: #F5F5F5;")
        layout.addWidget(title)

        body = QLabel(
            "<table width='100%' cellpadding='10' style='border-collapse: separate; border-spacing: 12px;'>"
            "<tr>"
            "<td style='background-color: #202226; border: 1px solid #2E323A; border-radius: 8px; padding: 14px; vertical-align: top; width: 50%;'>"
            "<h4 style='color: #60A5FA; margin-top: 0; font-size: 14px;'>Cursor Navigation</h4>"
            "<p style='color: #A1A1AA; line-height: 1.5; font-size: 12px;'>"
            "• <b style='color: #F5F5F5;'>Head Movement</b>: Move your nose tip smoothly. The mouse cursor tracks your motion smoothly with dead zone filtering.<br>"
            "• <b style='color: #F5F5F5;'>Resting Dead Zone</b>: Natural head micro-tremors within the neutral zone are filtered to prevent pointer drift.<br>"
            "• <b style='color: #F5F5F5;'>Click Stabilization</b>: Pointer freezes automatically during a wink click to ensure pinpoint accuracy."
            "</p>"
            "</td>"
            "<td style='background-color: #202226; border: 1px solid #2E323A; border-radius: 8px; padding: 14px; vertical-align: top; width: 50%;'>"
            "<h4 style='color: #34D399; margin-top: 0; font-size: 14px;'>Left & Right Clicking</h4>"
            "<p style='color: #A1A1AA; line-height: 1.5; font-size: 12px;'>"
            "• <b style='color: #F5F5F5;'>Left Click</b>: Quick left-eye wink (40ms – 650ms). Triggers exactly one left click.<br>"
            "• <b style='color: #F5F5F5;'>Right Click</b>: Quick right-eye wink (40ms – 650ms). Triggers exactly one right click.<br>"
            "• <b style='color: #F5F5F5;'>Blink Filtering</b>: Blinking both eyes together naturally never triggers accidental clicks."
            "</p>"
            "</td>"
            "</tr>"
            "<tr>"
            "<td style='background-color: #202226; border: 1px solid #2E323A; border-radius: 8px; padding: 14px; vertical-align: top;'>"
            "<h4 style='color: #FBBF24; margin-top: 0; font-size: 14px;'>Hands-Free Drag & Drop</h4>"
            "<p style='color: #A1A1AA; line-height: 1.5; font-size: 12px;'>"
            "• <b style='color: #F5F5F5;'>Hold to Grab</b>: Close and hold your left eye for >0.38s. Mouse button engages.<br>"
            "• <b style='color: #F5F5F5;'>Move to Drag</b>: Move your head to drag items, highlight text, or resize windows.<br>"
            "• <b style='color: #F5F5F5;'>Release to Drop</b>: Wink your left eye again to release the mouse button."
            "</p>"
            "</td>"
            "<td style='background-color: #202226; border: 1px solid #2E323A; border-radius: 8px; padding: 14px; vertical-align: top;'>"
            "<h4 style='color: #818CF8; margin-top: 0; font-size: 14px;'>Hands-Free Scroll & Zoom</h4>"
            "<p style='color: #A1A1AA; line-height: 1.5; font-size: 12px;'>"
            "• <b style='color: #F5F5F5;'>Scroll Mode</b>: Smile or show teeth. Tilt head UP to scroll up, DOWN to scroll down.<br>"
            "• <b style='color: #F5F5F5;'>Zoom Mode</b>: Smile + RAISE BOTH EYEBROWS. Tilt head UP to zoom in, DOWN to zoom out.<br>"
            "• <b style='color: #F5F5F5;'>Exit Mode</b>: Simply close your mouth to immediately return to normal cursor movement."
            "</p>"
            "</td>"
            "</tr>"
            "</table>"
            "<br>"
            "<div style='background-color: #202226; border: 1px solid #2E323A; border-radius: 8px; padding: 16px;'>"
            "<h4 style='color: #F87171; margin-top: 0; font-size: 14px;'>Keyboard Shortcuts & Emergency Failsafes</h4>"
            "<table width='100%' style='color: #A1A1AA; font-size: 12px; line-height: 1.7;'>"
            "<tr><td style='color: #F5F5F5; font-family: Consolas, monospace; width: 140px;'><b>[F8] or [M]</b></td><td>Toggle Real Mouse Control ON/OFF (Disabled by default for safety).</td></tr>"
            "<tr><td style='color: #FCA5A5; font-family: Consolas, monospace;'><b>[F9] or [E]</b></td><td><b style='color: #F87171;'>EMERGENCY STOP</b>: Instantly halts cursor, releases all held buttons, and disables mouse actuation.</td></tr>"
            "<tr><td style='color: #F5F5F5; font-family: Consolas, monospace;'><b>[C]</b></td><td>Launch Calibration Wizard to calibrate head posture and eye controls.</td></tr>"
            "<tr><td style='color: #F5F5F5; font-family: Consolas, monospace;'><b>[R]</b></td><td>Reset internal trackers and state machines to defaults.</td></tr>"
            "<tr><td style='color: #F5F5F5; font-family: Consolas, monospace;'><b>[Escape]</b></td><td>Safely exit the HeadMouseAI application.</td></tr>"
            "<tr><td style='color: #F5F5F5; font-family: Consolas, monospace;'><b>[Ctrl+Shift+D]</b></td><td>Toggle Hands-Free Dictation Mode ON/OFF.</td></tr>"
            "<tr><td style='color: #6EE7B7; font-family: Consolas, monospace;'><b>Voice Commands</b></td><td>Hands-free voice commands to activate mouse, scrolling, and dictation.</td></tr>"
            "<tr><td style='color: #A7B0BC; font-family: Consolas, monospace;'><b>Corner Failsafe</b></td><td>Moving the physical mouse cursor to any screen corner immediately disengages automation.</td></tr>"
            "</table>"
            "</div>"
        )
        body.setTextFormat(Qt.TextFormat.RichText)
        body.setWordWrap(True)
        layout.addWidget(body)
        layout.addStretch(1)

        scroll.setWidget(container)
        tab_layout = QVBoxLayout(tab)
        tab_layout.setContentsMargins(0, 0, 0, 0)
        tab_layout.addWidget(scroll)
        return tab

    def _init_worker(self) -> None:
        """Create and connect the VisionWorker and VoiceWorker threads."""
        self.worker = VisionWorker(self.settings, self)
        self.worker.sig_frame_ready.connect(self.video_widget.update_frame)
        self.worker.sig_telemetry.connect(self._on_telemetry_received)
        self.worker.sig_mouse_state_changed.connect(self._on_mouse_state_changed)
        self.worker.sig_calibration_progress.connect(self._on_calibration_progress)
        self.worker.sig_calibration_complete.connect(self._on_calibration_complete)
        self.worker.sig_status_message.connect(self._on_status_message)
        self.worker.sig_alert.connect(self._on_alert_received)

        # Initialize VoiceWorker thread
        self.voice_worker = VoiceWorker(self.settings, self)
        self.text_injector = TextInjector(restore_clipboard=self.settings.voice.restore_clipboard)
        self.voice_worker.sig_status.connect(self._on_voice_status_changed)
        self.voice_worker.sig_audio_level.connect(self.voice_widget.update_audio_level)
        self.voice_worker.sig_transcription.connect(self._on_voice_transcription)
        self.voice_worker.sig_command.connect(self._on_voice_command)
        self.voice_worker.sig_error.connect(self._on_voice_error)
        self.voice_worker.sig_dictation_state.connect(self.voice_widget.set_dictating_state)
        self.voice_worker.sig_engine_used.connect(self.voice_widget.set_engine)

        # Initialize dashboard engine badge to reflect configured STT mode
        stt_mode = getattr(self.settings.voice, "stt_mode", "cloud_first")
        if stt_mode == "offline":
            self.voice_widget.set_engine("LOCAL WHISPER")
        elif not self.voice_worker.whisper.groq_client.is_configured:
            self.voice_widget.set_engine("API KEY MISSING")
        else:
            self.voice_widget.set_engine("LOCAL WHISPER")

        if getattr(self.settings.voice, "enabled", True):
            self.voice_worker.start()

        # Initialize InputOwnershipCoordinator
        self.input_coordinator = InputOwnershipCoordinator(
            vision_worker=self.worker,
            keyboard_controller=self.keyboard_controller,
            parent=self,
        )
        self.input_coordinator.sig_mode_changed.connect(self._on_input_ownership_mode_changed)

        # Initialize Always-On-Top Floating Accessibility Control Panel
        self.floating_panel = FloatingControlPanel(self.settings, None)
        self.voice_worker.sig_dictation_state.connect(self.floating_panel.update_dictation_state)
        self.voice_worker.sig_mode_changed.connect(self.floating_panel.update_mode_badge)

        self.floating_panel.sig_command_requested.connect(self._on_voice_command)
        self.floating_panel.sig_toggle_dictation.connect(self._on_panel_toggle_dictation)
        self.floating_panel.sig_toggle_listening.connect(self._on_panel_toggle_listening)
        self.floating_panel.sig_toggle_mouse.connect(self._on_toggle_real_mouse)
        self.floating_panel.sig_scroll.connect(self._on_panel_scroll)
        self.floating_panel.sig_stop_all.connect(self._on_emergency_stop)
        self.floating_panel.sig_open_main.connect(self._on_open_main_window)

        # Wire Floating Panel Cursor signals
        self.floating_panel.sig_cursor_on.connect(self._on_ai_cursor_on)
        self.floating_panel.sig_cursor_off.connect(self._on_ai_cursor_off)
        self.floating_panel.sig_cursor_pause.connect(self._on_ai_cursor_pause)
        self.floating_panel.sig_cursor_resume.connect(self._on_ai_cursor_resume)
        self.floating_panel.sig_calibrate_cursor.connect(self._on_calibrate_requested)
        self.floating_panel.sig_recenter_cursor.connect(lambda: self._on_reset_requested(confirm=False))

        # Initialize Dual Mouse Ownership button state
        self._update_ownership_buttons("MANUAL_MODE")

        if hasattr(self, "settings_tab") and self.settings_tab:
            self.settings_tab.sig_show_floating_panel.connect(self._toggle_floating_panel_visibility)
            self.settings_tab.sig_floating_panel_toggled.connect(self._on_settings_panel_toggled)

        if getattr(self.settings.accessibility, "auto_show_panel", True):
            self.floating_panel.show()

    def _init_hotkeys(self) -> None:
        """Initialize unified window shortcuts and background hardware polling."""
        # 1. Window-level shortcuts (reliable regardless of which child widget has focus)
        self.shortcut_f8 = QShortcut(QKeySequence(Qt.Key.Key_F8), self)
        self.shortcut_f8.setContext(Qt.ShortcutContext.WindowShortcut)
        self.shortcut_f8.activated.connect(self._on_toggle_real_mouse)

        self.shortcut_m = QShortcut(QKeySequence(Qt.Key.Key_M), self)
        self.shortcut_m.setContext(Qt.ShortcutContext.WindowShortcut)
        self.shortcut_m.activated.connect(self._on_toggle_real_mouse)

        self.shortcut_f9 = QShortcut(QKeySequence(Qt.Key.Key_F9), self)
        self.shortcut_f9.setContext(Qt.ShortcutContext.WindowShortcut)
        self.shortcut_f9.activated.connect(self._on_emergency_stop)

        self.shortcut_e = QShortcut(QKeySequence(Qt.Key.Key_E), self)
        self.shortcut_e.setContext(Qt.ShortcutContext.WindowShortcut)
        self.shortcut_e.activated.connect(self._on_emergency_stop)

        self.shortcut_c = QShortcut(QKeySequence(Qt.Key.Key_C), self)
        self.shortcut_c.setContext(Qt.ShortcutContext.WindowShortcut)
        self.shortcut_c.activated.connect(self._on_calibrate_requested)

        self.shortcut_r = QShortcut(QKeySequence(Qt.Key.Key_R), self)
        self.shortcut_r.setContext(Qt.ShortcutContext.WindowShortcut)
        self.shortcut_r.activated.connect(self._on_reset_requested)

        # Dictation shortcut: Ctrl+Shift+D
        self.shortcut_dictation = QShortcut(QKeySequence("Ctrl+Shift+D"), self)
        self.shortcut_dictation.setContext(Qt.ShortcutContext.WindowShortcut)
        self.shortcut_dictation.activated.connect(self._on_toggle_dictation)

        self.shortcut_esc = QShortcut(QKeySequence(Qt.Key.Key_Escape), self)
        self.shortcut_esc.setContext(Qt.ShortcutContext.WindowShortcut)
        self.shortcut_esc.activated.connect(self.close)

        # 2. Global hardware hotkey polling (user32 GetAsyncKeyState for background actuation)
        self.hotkey_timer = QTimer(self)
        self.hotkey_timer.timeout.connect(self._poll_global_hotkeys)
        self.hotkey_timer.start(16)  # ~60 Hz

    def _poll_global_hotkeys(self) -> None:
        """Poll physical F8 / F9 keys globally so shortcuts work even when window is not focused."""
        # When window is focused, QShortcut handles the event cleanly inside Qt.
        # Global polling handles background actuation when window is unfocused.
        if self.isActiveWindow():
            self._prev_f8 = is_windows_key_pressed(VK_F8)
            self._prev_f9 = is_windows_key_pressed(VK_F9)
            return

        f8_down = is_windows_key_pressed(VK_F8)
        if f8_down and not self._prev_f8:
            logger.info("Global Hotkey F8 triggered (unfocused).")
            self._on_toggle_real_mouse()
        self._prev_f8 = f8_down

        f9_down = is_windows_key_pressed(VK_F9)
        if f9_down and not self._prev_f9:
            logger.warning("Global Hotkey F9 Emergency Stop triggered (unfocused).")
            self._on_emergency_stop()
        self._prev_f9 = f9_down

    def keyPressEvent(self, event: QKeyEvent) -> None:
        """Handle active window shortcut keys with auto-repeat suppression."""
        if event.isAutoRepeat():
            event.accept()
            return
        k = event.key()
        if k in (Qt.Key.Key_F8, Qt.Key.Key_M):
            self._on_toggle_real_mouse()
        elif k in (Qt.Key.Key_F9, Qt.Key.Key_E):
            self._on_emergency_stop()
        elif k == Qt.Key.Key_C:
            self._on_calibrate_requested()
        elif k == Qt.Key.Key_R:
            self._on_reset_requested()
        elif k == Qt.Key.Key_Escape:
            self.close()
        else:
            super().keyPressEvent(event)

    @Slot()
    def _on_start_tracking(self) -> None:
        if self.worker and not self.worker.isRunning():
            self.worker.start()
            self.control_bar.set_tracking_state(True)
            self.hdr_badge_tracking.set_state("ACTIVE", "TRACKING")
            self.card_cam.set_status("Connected", "OK")
            self.card_face.set_status("Searching...", "WARNING")
            self.lbl_status.setText("Tracking Active | Calibrating Neutral Center...")
            logger.info("Tracking started from GUI.")

    @Slot()
    def _on_stop_tracking(self) -> None:
        if self.worker:
            self.worker.stop_tracking()
            self.video_widget.clear_frame()
            self.control_bar.set_tracking_state(False)
            self.hdr_badge_camera.set_state("NORMAL", "OFFLINE")
            self.hdr_badge_tracking.set_state("NORMAL", "STOPPED")
            self.hdr_badge_mouse.set_state("DISABLED", "MOUSE OFF")
            self.card_cam.set_status("Offline", "OFFLINE")
            self.card_face.set_status("Offline", "OFFLINE")
            self.card_mouse.set_status("Disabled [F8]", "NORMAL")
            self.lbl_status.setText("Tracking Stopped | Real Mouse: DISABLED")
            logger.info("Tracking stopped from GUI.")

    @Slot()
    def _on_toggle_real_mouse(self) -> None:
        """Debounced real mouse toggle handler."""
        now_mono = time.monotonic()
        if now_mono - self._last_f8_trigger_time < 0.35:
            return
        self._last_f8_trigger_time = now_mono

        if self.worker:
            self.worker.toggle_real_mouse()

    @Slot()
    def _on_emergency_stop(self) -> None:
        """Debounced emergency stop handler."""
        now_mono = time.monotonic()
        if now_mono - self._last_f9_trigger_time < 0.35:
            return
        self._last_f9_trigger_time = now_mono

        if self.worker:
            self.worker.trigger_emergency_stop()
        if self.input_coordinator:
            self.input_coordinator.pause_all()
        if self.voice_worker and self.voice_worker.is_dictating:
            self.voice_worker.set_dictating(False)
        if hasattr(self, "floating_panel") and self.floating_panel:
            self.floating_panel.update_mode_badge("STOPPED")

    @Slot(bool, str)
    def _on_mouse_state_changed(self, enabled: bool, state_label: str) -> None:
        """Immediately update all UI indicators when mouse state changes."""
        self.control_bar.set_mouse_state(enabled, state_label)
        if hasattr(self, "floating_panel") and self.floating_panel:
            self.floating_panel.update_mouse_state(enabled, state_label)
        if hasattr(self, "ai_cursor_widget") and self.ai_cursor_widget:
            self.ai_cursor_widget.update_mouse_state(enabled, state_label)
        if state_label == "EMERGENCY_STOP":
            self.hdr_badge_mouse.set_state("EMERGENCY_STOP", "EMERGENCY")
            self.card_mouse.set_status("Emergency Stop", "ERROR")
            self.lbl_status.setText("EMERGENCY STOP ACTIVATED! (Press F8 to re-enable)")
        elif enabled:
            self.hdr_badge_mouse.set_state("ENABLED", "MOUSE ON")
            self.card_mouse.set_status("Active [F8]", "OK")
            self.lbl_status.setText("Real Mouse Control: ENABLED (Press F8 or M to disable)")
        else:
            self.hdr_badge_mouse.set_state("DISABLED", "MOUSE OFF")
            self.card_mouse.set_status("Disabled [F8]", "NORMAL")
            self.lbl_status.setText("Real Mouse Control: DISABLED (Press F8 or M to enable)")

    @Slot()
    def _on_calibrate_requested(self) -> None:
        if self.worker:
            self._calib_dialog = CalibrationWizard(worker=self.worker, parent=self)
            self._calib_dialog.exec()
            self._calib_dialog = None
            self.settings_tab.populate_from_settings(self.settings)

    @Slot()
    def _on_reset_requested(self, confirm: bool = True) -> None:
        if not self.worker:
            return
        if confirm:
            reply = QMessageBox.question(
                self,
                "Reset Tracking Confirmation",
                "Are you sure you want to reset all tracking baselines, smoothers, and gesture state machines to their defaults?\n\nThis will clear current cursor calibration.",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if reply != QMessageBox.StandardButton.Yes:
                return
        self.worker.nose_tracker.reset()
        if hasattr(self.worker.cursor, "recalibrate"):
            self.worker.cursor.recalibrate()
        elif hasattr(self.worker.cursor, "reset"):
            self.worker.cursor.reset()
        self.worker.blink_detector.reset()
        self.worker.gesture_zoom.reset()
        self.lbl_status.setText("Trackers Reset to Defaults.")
        logger.info("Trackers reset confirmed and executed from GUI.")

    @Slot(dict)
    def _on_telemetry_received(self, t: dict) -> None:
        self.video_widget.update_telemetry(t)
        self.telemetry_widget.update_telemetry(t)
        if hasattr(self, "ai_cursor_widget") and self.ai_cursor_widget:
            self.ai_cursor_widget.update_telemetry(t)

        # Header status pills
        has_face = bool(t.get("has_face", False))
        self.hdr_badge_camera.set_state("OK" if has_face else "NORMAL", "CAMERA ON" if has_face else "NO FACE")
        self.hdr_badge_tracking.set_state("ACTIVE", "TRACKING")

        # 4 Dashboard Status Cards
        self.card_cam.set_status("Connected", "OK")
        if has_face:
            self.card_face.set_status("Detected (Locked)", "OK")
        else:
            self.card_face.set_status("Searching...", "WARNING")

        if t.get("is_calibrated", False):
            self.card_calib.set_status("Complete", "OK")
        else:
            self.card_calib.set_status("Pending", "WARNING")

        if t.get("emergency_stopped", False):
            self.hdr_badge_mouse.set_state("EMERGENCY_STOP", "STOPPED")
            self.card_mouse.set_status("Emergency Stop", "ERROR")
        elif t.get("real_mouse_enabled", False):
            self.hdr_badge_mouse.set_state("ENABLED", "MOUSE ON")
            self.card_mouse.set_status("Active [F8]", "OK")
        else:
            self.hdr_badge_mouse.set_state("DISABLED", "MOUSE OFF")
            self.card_mouse.set_status("Disabled [F8]", "NORMAL")

        # Expandable diagnostics updates
        fps = t.get("fps", 0.0)
        lat = t.get("latency_ms", 0.0)
        inf = t.get("inference_ms", 0.0)
        self.lbl_dash_fps.setText(f"{fps:.1f} FPS ({lat:.0f} ms latency)")
        self.lbl_dash_inf.setText(f"{inf:.1f} ms")

        l_ear = t.get("left_ear", 0.0)
        r_ear = t.get("right_ear", 0.0)
        l_st = t.get("left_eye_state", "OPEN")
        r_st = t.get("right_eye_state", "OPEN")
        self.lbl_dash_lear.setText(f"{l_ear:.2f} [{l_st}]")
        self.lbl_dash_rear.setText(f"{r_ear:.2f} [{r_st}]")

        cpu = t.get("cpu_percent", 0.0)
        ram = t.get("ram_mb", 0.0)
        self.lbl_dash_sys.setText(f"CPU: {cpu:.1f}% | RAM: {ram:.0f} MB")
        self.lbl_dash_mode.setText(t.get("mode", "NORMAL"))

    @Slot(float)
    def _on_calibration_progress(self, ratio: float) -> None:
        if self._calib_dialog and hasattr(self._calib_dialog, "update_progress"):
            self._calib_dialog.update_progress(ratio)

    @Slot()
    def _on_calibration_complete(self) -> None:
        if self._calib_dialog:
            self._calib_dialog.accept()
        self.lbl_status.setText("Calibration Complete | Ready (Press F8 to Enable Real Mouse)")
        self.card_calib.set_status("Complete", "OK")

    @Slot(str, str)
    def _on_status_message(self, level: str, msg: str) -> None:
        self.lbl_status.setText(f"[{level}] {msg}")

    @Slot(str, str)
    def _on_alert_received(self, title: str, body: str) -> None:
        QMessageBox.warning(self, title, body)

    @Slot(dict)
    def _on_settings_changed(self, diff: dict) -> None:
        if self.worker:
            self.worker.update_dynamic_settings(diff)

    @Slot(int)
    def _on_camera_changed(self, idx: int) -> None:
        if self.worker:
            self.worker.request_camera_switch(idx)

    @Slot(bool)
    def _on_toggle_mesh(self, show: bool) -> None:
        if self.worker:
            self.worker.set_show_mesh(show)

    @Slot(bool)
    def _on_toggle_cursor(self, show: bool) -> None:
        if self.worker:
            self.worker.set_show_cursor(show)

    # ---------------- Voice Engine Handlers ---------------- #
    @Slot()
    def _on_toggle_dictation(self) -> None:
        """Toggle dictation on/off."""
        if self.voice_worker:
            self.voice_worker.toggle_dictation()

    @Slot(str)
    def _on_insert_dictation_text(self, text: str) -> None:
        """Inject dictation text into active target window."""
        if self.text_injector and text:
            ok = self.text_injector.inject_text(text)
            if ok:
                self.lbl_status.setText(f"Inserted dictation ({len(text)} chars) at cursor.")

    @Slot(str)
    def _on_voice_status_changed(self, status: str) -> None:
        """Update UI badges with voice engine status."""
        self.voice_widget.set_status(status)
        st_u = status.upper()
        if "DICTAT" in st_u:
            self.hdr_badge_voice.set_state("ACTIVE", "DICTATING")
        elif "TRANSCRIB" in st_u:
            self.hdr_badge_voice.set_state("WARNING", "TRANSCRIBING")
        elif "LISTEN" in st_u or "READY" in st_u:
            self.hdr_badge_voice.set_state("OK", "VOICE ON")
        elif "MIC" in st_u or "ERR" in st_u:
            self.hdr_badge_voice.set_state("ERROR", "MIC ERR")
        else:
            self.hdr_badge_voice.set_state("NORMAL", "VOICE IDLE")

    @Slot(str, str)
    def _on_voice_transcription(self, text: str, lang: str) -> None:
        """Handle new transcribed speech chunk."""
        self.voice_widget.append_text(text)
        clean_text = (text or "").strip()
        self.lbl_status.setText(f"Dictation [{lang}]: {clean_text[:40]}...")

    @Slot(str)
    def _on_voice_command(self, cmd_name: str) -> None:
        """Dispatch verified voice command from strict allowlist."""
        logger.info(f"MainWindow executing voice command: '{cmd_name}'")
        self.lbl_status.setText(f"Voice Command Executed: [{cmd_name.upper()}]")

        norm_name = cmd_name.strip().lower()
        acc_cmd: Optional[AccessibilityCommand] = None
        try:
            acc_cmd = AccessibilityCommand(norm_name)
        except ValueError:
            pass

        # 1. Text & Keyboard editing actions
        if acc_cmd in (
            AccessibilityCommand.BACKSPACE,
            AccessibilityCommand.DELETE_WORD,
            AccessibilityCommand.CLEAR_FIELD,
            AccessibilityCommand.SELECT_ALL,
            AccessibilityCommand.COPY,
            AccessibilityCommand.PASTE,
            AccessibilityCommand.ENTER,
            AccessibilityCommand.NEW_LINE,
            AccessibilityCommand.TAB,
            AccessibilityCommand.UNDO,
            AccessibilityCommand.REDO,
        ):
            self.keyboard_controller.execute_command(acc_cmd)
            self._speak_feedback(acc_cmd.value.replace("_", " "))

        # 2. Mouse & Navigation actions
        elif acc_cmd == AccessibilityCommand.MOUSE_ON or norm_name in ("mouse_on", "enable_mouse", "turn_on_head_mouse"):
            self._set_input_mode("HEADMOUSE_MODE")
            self._speak_feedback("Head mouse on")

        elif acc_cmd == AccessibilityCommand.MOUSE_OFF or norm_name in ("mouse_off", "disable_mouse", "turn_off_head_mouse"):
            self._set_input_mode("MANUAL_MODE")
            self._speak_feedback("Head mouse off")

        elif acc_cmd == AccessibilityCommand.PAUSE_CURSOR or norm_name == "pause_cursor":
            if self.worker:
                self.worker.pause_cursor()
            self._speak_feedback("Cursor paused")

        elif acc_cmd == AccessibilityCommand.RESUME_CURSOR or norm_name == "resume_cursor":
            if self.worker:
                self.worker.resume_cursor()
            self._speak_feedback("Cursor resumed")

        elif acc_cmd == AccessibilityCommand.CALIBRATE_CURSOR or norm_name in ("calibrate_cursor", "calibrate", "calibrate_my_mouse"):
            self._on_calibrate_requested()
            self._speak_feedback("Calibrating")

        elif acc_cmd == AccessibilityCommand.SCROLL_UP or norm_name == "scroll_up":
            if self.worker and self.worker.mouse_controller:
                self.worker.mouse_controller.scroll(120)

        elif acc_cmd == AccessibilityCommand.SCROLL_DOWN or norm_name == "scroll_down":
            if self.worker and self.worker.mouse_controller:
                self.worker.mouse_controller.scroll(-120)

        elif acc_cmd == AccessibilityCommand.RECENTER or norm_name in ("recenter", "center"):
            self._on_reset_requested(confirm=False)
            self._speak_feedback("Recentered")

        # 3. Dictation controls
        elif acc_cmd == AccessibilityCommand.TYPING_ON or norm_name in ("start_dictation", "typing_on"):
            if self.voice_worker:
                self.voice_worker.set_dictating(True)
            self._speak_feedback("Typing on")

        elif acc_cmd == AccessibilityCommand.TYPING_OFF or norm_name in ("stop_dictation", "typing_off"):
            if self.voice_worker:
                self.voice_worker.set_dictating(False)
            self._speak_feedback("Typing off")

        # 4. Safety & Stops
        elif acc_cmd in (AccessibilityCommand.EMERGENCY_STOP, AccessibilityCommand.STOP_ALL) or norm_name in ("emergency_stop", "stop_all", "stop_everything"):
            self._on_emergency_stop()
            self._set_input_mode("PAUSED_MODE")
            self._speak_feedback("Emergency stop")

        elif norm_name == "stop":
            if self.worker and self.worker.isRunning():
                self._on_stop_tracking()
            self._speak_feedback("Stopped")

    # ---------------- AI Cursor Handlers ---------------- #
    @Slot()
    def _on_ai_cursor_on(self) -> None:
        """Start tracking and enable real mouse control."""
        if self.worker:
            if not self.worker.isRunning():
                self._on_start_tracking()
            self.worker.set_real_mouse_enabled(True)
            self.worker.resume_cursor()
        if self.ai_cursor_widget:
            self.ai_cursor_widget.update_cursor_status("ACTIVE")
        if self.floating_panel:
            self.floating_panel.update_ai_cursor_status("ACTIVE")
        self._speak_feedback("AI Cursor on")
        self.lbl_status.setText("AI Cursor: ENABLED")

    @Slot()
    def _on_ai_cursor_off(self) -> None:
        """Disable real mouse control while leaving tracking optionally active."""
        if self.worker:
            self.worker.set_real_mouse_enabled(False)
        if self.ai_cursor_widget:
            self.ai_cursor_widget.update_cursor_status("OFF")
        if self.floating_panel:
            self.floating_panel.update_ai_cursor_status("OFF")
        self._speak_feedback("AI Cursor off")
        self.lbl_status.setText("AI Cursor: DISABLED")

    @Slot()
    def _on_ai_cursor_pause(self) -> None:
        """Pause cursor movement."""
        if self.worker:
            self.worker.pause_cursor()
        if self.ai_cursor_widget:
            self.ai_cursor_widget.set_cursor_paused(True)
        if self.floating_panel:
            self.floating_panel.update_ai_cursor_status("PAUSED")
        self._speak_feedback("Cursor paused")
        self.lbl_status.setText("AI Cursor: PAUSED")

    @Slot()
    def _on_ai_cursor_resume(self) -> None:
        """Resume cursor movement."""
        if self.worker:
            self.worker.resume_cursor()
        if self.ai_cursor_widget:
            self.ai_cursor_widget.set_cursor_paused(False)
        if self.floating_panel:
            self.floating_panel.update_ai_cursor_status("ACTIVE" if self.worker and self.worker.mouse_controller.enabled else "OFF")
        self._speak_feedback("Cursor resumed")
        self.lbl_status.setText("AI Cursor: RESUMED")

    @Slot(float)
    def _on_cursor_sensitivity_changed(self, sens: float) -> None:
        if self.worker:
            self.worker.update_dynamic_settings({"sensitivity": sens})
        self.settings.save()

    @Slot(float)
    def _on_cursor_smoothing_changed(self, smooth: float) -> None:
        if self.worker:
            self.worker.update_dynamic_settings({"smoothing_strength": smooth})
        self.settings.save()

    def _speak_feedback(self, text: str) -> None:
        """Speak brief TTS audio confirmation if enabled in accessibility settings."""
        pass

    @Slot(bool)
    def _on_panel_toggle_dictation(self, active: bool) -> None:
        if self.voice_worker:
            self.voice_worker.set_dictating(active)

    @Slot(bool)
    def _on_panel_toggle_listening(self, active: bool) -> None:
        if self.voice_worker:
            self.voice_worker.set_paused(not active)
        if self.floating_panel:
            self.floating_panel.update_listening_state(active)

    @Slot(int)
    def _on_panel_scroll(self, amount: int) -> None:
        if self.worker and self.worker.mouse_controller:
            self.worker.mouse_controller.scroll(amount)

    @Slot()
    def _toggle_floating_panel_visibility(self) -> None:
        if self.floating_panel:
            if self.floating_panel.isVisible():
                self.floating_panel.hide()
            else:
                self.floating_panel.show()

    @Slot()
    def _toggle_browser_agent_dialog(self) -> None:
        """Open or bring to front the isolated Browser Agent panel."""
        if self._browser_agent_dialog is None:
            from gui.dialogs.browser_agent_dialog import BrowserAgentDialog

            self._browser_agent_dialog = BrowserAgentDialog(self)
        if self._browser_agent_dialog.isVisible():
            self._browser_agent_dialog.raise_()
            self._browser_agent_dialog.activateWindow()
        else:
            self._browser_agent_dialog.refresh_provider_status()
            self._browser_agent_dialog.show()
            self._browser_agent_dialog.raise_()
            self._browser_agent_dialog.activateWindow()

    @Slot(bool)
    def _on_settings_panel_toggled(self, checked: bool) -> None:
        if self.floating_panel:
            if checked:
                self.floating_panel.show()
            else:
                self.floating_panel.hide()

    @Slot(str)
    def _on_voice_error(self, err_msg: str) -> None:
        """Handle voice error message."""
        logger.warning(f"Voice engine warning/error: {err_msg}")
        self.lbl_status.setText(f"Voice Subsystem: {err_msg}")

    @Slot(int)
    def _on_voice_mic_changed(self, dev_idx: int) -> None:
        if self.voice_worker:
            self.voice_worker.switch_device(dev_idx)

    @Slot(str)
    def _on_voice_model_changed(self, model_name: str) -> None:
        if self.voice_worker:
            self.voice_worker.switch_model(model_name)

    @Slot(str)
    def _on_voice_lang_changed(self, lang: str) -> None:
        if self.voice_worker:
            self.voice_worker.switch_language(lang)
        self.settings.voice.language = lang
        self.settings.save()
        if hasattr(self, "settings_tab") and self.settings_tab:
            self.settings_tab.set_voice_language(lang)
        if hasattr(self, "voice_widget") and self.voice_widget:
            self.voice_widget.set_language(lang)
        self.lbl_status.setText(f"Voice typing language set to: {lang.upper()}")

    @Slot(bool)
    def _on_voice_enabled_changed(self, enabled: bool) -> None:
        if self.voice_worker:
            self.voice_worker.set_paused(not enabled)

    @Slot(float)
    def _on_voice_threshold_changed(self, thresh: float) -> None:
        if self.voice_worker:
            self.voice_worker.set_vad_threshold(thresh)

    # ---------------- Input Ownership & Settings Handlers ---------------- #
    @Slot()
    def _on_open_main_window(self) -> None:
        """Show and raise the main HeadMouseAI window."""
        self.showNormal()
        self.raise_()
        self.activateWindow()

    @Slot(str)
    def _set_input_mode(self, mode_str: str) -> None:
        """User switched input ownership mode via button, voice, or shortcut."""
        logger.info(f"MainWindow setting input ownership mode: {mode_str}")
        if hasattr(self, "input_coordinator") and self.input_coordinator:
            self.input_coordinator.set_mode(mode_str)
        else:
            self._on_input_ownership_mode_changed(mode_str)

    @Slot(str)
    def _on_input_ownership_mode_changed(self, mode_str: str) -> None:
        """Handle input ownership change."""
        clean_mode = mode_str.replace("_MODE", "")
        logger.info(f"Active input ownership mode updated: {clean_mode}")

        self._update_ownership_buttons(clean_mode)
        if hasattr(self, "card_mouse") and self.card_mouse:
            cat = "OK" if "HEAD" in clean_mode else ("WARNING" if "PAUSE" in clean_mode else "NORMAL")
            self.card_mouse.set_status(clean_mode, cat)

        if hasattr(self, "hdr_badge_mouse") and self.hdr_badge_mouse:
            cat = "OK" if "HEAD" in clean_mode else ("WARNING" if "PAUSE" in clean_mode else "NORMAL")
            self.hdr_badge_mouse.set_state(cat, clean_mode)

        if hasattr(self, "floating_panel") and self.floating_panel:
            self.floating_panel.update_mode_badge(clean_mode)

    def _update_ownership_buttons(self, active_mode: str) -> None:
        """Highlight active ownership button with tactile Claymorphism 3D styling."""
        if not hasattr(self, "_ownership_buttons"):
            return

        mode_u = active_mode.upper()
        for mode_key, btn in self._ownership_buttons:
            is_active = (mode_key == mode_u) or (mode_key.replace("_MODE", "") == mode_u)
            if is_active:
                if "PAUSE" in mode_key:
                    bg = "#FEF2F2"
                    border = "#FCA5A5"
                    border_b = "#EF4444"
                    color = "#DC2626"
                elif "HEAD" in mode_key:
                    bg = "#ECFDF5"
                    border = "#A7F3D0"
                    border_b = "#10B981"
                    color = "#047857"
                else:
                    bg = "#F8FAFC"
                    border = "#CBD5E1"
                    border_b = "#94A3B8"
                    color = "#1E2229"

                btn.setStyleSheet(f"""
                    QPushButton {{
                        background-color: {bg};
                        color: {color};
                        border: 1.5px solid {border};
                        border-bottom: 3px solid {border_b};
                        border-radius: 8px;
                        font-size: 11px;
                        font-weight: 800;
                        padding: 4px 12px;
                    }}
                """)
            else:
                btn.setStyleSheet("""
                    QPushButton {{
                        background-color: #FFFFFF;
                        color: #5B6275;
                        border: 1px solid #DFE4F0;
                        border-bottom: 3px solid #CBD5E1;
                        border-radius: 8px;
                        font-size: 11px;
                        font-weight: 700;
                        padding: 4px 12px;
                    }}
                    QPushButton:hover {{
                        background-color: #F1F5F9;
                        color: #1E2229;
                        border-color: #CBD5E1;
                    }}
                    QPushButton:pressed {{
                        border-bottom: 1px solid #CBD5E1;
                        margin-top: 2px;
                    }}
                """)

    @Slot(str)
    def _on_groq_key_changed(self, key: str) -> None:
        if self.voice_worker:
            self.voice_worker.set_groq_api_key(key)
        stt_mode = getattr(self.settings.voice, "stt_mode", "cloud_first")
        if stt_mode == "offline":
            self.voice_widget.set_engine("LOCAL WHISPER")
        elif not (self.voice_worker and self.voice_worker.whisper.groq_client.is_configured):
            self.voice_widget.set_engine("API KEY MISSING")
        else:
            self.voice_widget.set_engine("LOCAL WHISPER")

    @Slot(str)
    def _on_stt_mode_changed(self, mode: str) -> None:
        if self.voice_worker:
            self.voice_worker.set_stt_mode(mode)
        if mode == "offline":
            self.voice_widget.set_engine("LOCAL WHISPER")
        elif not (self.voice_worker and self.voice_worker.whisper.groq_client.is_configured):
            self.voice_widget.set_engine("API KEY MISSING")
        else:
            self.voice_widget.set_engine("LOCAL WHISPER")

    def cleanup(self) -> None:
        """Clean shutdown hook: ensures camera, audio, timers, and worker threads are safely stopped."""
        self._is_closing = True
        logger.info("MainWindow cleaning up: shutting down workers...")
        if hasattr(self, "_welcome_timer") and self._welcome_timer and self._welcome_timer.isActive():
            self._welcome_timer.stop()
        if hasattr(self, "hotkey_timer") and self.hotkey_timer.isActive():
            self.hotkey_timer.stop()
        if self.worker:
            self.worker.stop_tracking()
        if self.voice_worker and self.voice_worker.isRunning():
            self.voice_worker.stop()
        if hasattr(self, "floating_panel") and self.floating_panel:
            self.floating_panel.close()
        if hasattr(self, "_browser_agent_dialog") and self._browser_agent_dialog:
            self._browser_agent_dialog.shutdown_agent()
            self._browser_agent_dialog.close()

    def closeEvent(self, event: QCloseEvent) -> None:
        """Clean shutdown hook: ensures camera and held mouse buttons are safely released."""
        self.cleanup()
        event.accept()

    def close(self) -> bool:
        """Ensure cleanup runs even if window was not shown before close."""
        self.cleanup()
        return super().close()
