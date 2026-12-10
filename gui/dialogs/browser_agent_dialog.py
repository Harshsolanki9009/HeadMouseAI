"""Standalone non-modal Browser Agent panel for HeadMouseAI.

Provides an isolated, responsive Claymorphism interface for Browser Use automation with
clearly separated:
- Execution status & active provider readiness
- Task input
- Start / Stop controls
- Prominent Final Result viewer
- Live Activity step log
"""

from __future__ import annotations

from typing import Optional

from PySide6.QtCore import Qt, Slot
from PySide6.QtGui import QCloseEvent, QIcon
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSizePolicy,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from ai_provider.browser_agent import (
    BrowserAgentWorker,
    get_missing_api_key_message,
    is_browser_use_available,
    resolve_browser_llm_config,
)
from gui.styles import (
    CLAYMORPHISM_THEME_QSS,
    CLAY_BORDER,
    CLAY_BORDER_BOTTOM,
    CLAY_SURFACE,
    CLAY_TEXT_PRIMARY,
    CLAY_TEXT_SECONDARY,
)
from gui.widgets.telemetry_cards import StatusBadge
from utils.logger import logger
from utils.resource import get_icon_path


class BrowserAgentDialog(QDialog):
    """Minimal, responsive Claymorphism control panel for isolated Browser Use automation."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("HeadMouseAI — Browser Agent")
        self.resize(660, 680)
        self.setMinimumSize(460, 480)
        self.setModal(False)
        self.setStyleSheet(CLAYMORPHISM_THEME_QSS)

        icon_path = get_icon_path("app_icon.png")
        if icon_path.is_file():
            self.setWindowIcon(QIcon(str(icon_path)))

        self._worker: Optional[BrowserAgentWorker] = None
        self._init_ui()
        self.refresh_provider_status()

    @staticmethod
    def _card_style(border_color: str = CLAY_BORDER, bottom_color: str = CLAY_BORDER_BOTTOM) -> str:
        return (
            f"QFrame {{ background-color: {CLAY_SURFACE}; border: 1px solid {border_color}; "
            f"border-bottom: 3px solid {bottom_color}; border-radius: 12px; padding: 10px; }}"
        )

    def _init_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 12, 14, 12)
        root.setSpacing(10)

        # ---------------- 1. Header & Execution Status ---------------- #
        status_card = QFrame()
        status_card.setStyleSheet(self._card_style())
        status_card.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Maximum)
        sc_layout = QVBoxLayout(status_card)
        sc_layout.setContentsMargins(10, 8, 10, 8)
        sc_layout.setSpacing(6)

        hdr = QHBoxLayout()
        hdr.setSpacing(8)
        title = QLabel("🌐 Browser Agent")
        title.setStyleSheet(f"font-size: 16px; font-weight: 800; color: {CLAY_TEXT_PRIMARY}; border: none;")
        title.setSizePolicy(QSizePolicy.Policy.MinimumExpanding, QSizePolicy.Policy.Preferred)
        hdr.addWidget(title)
        hdr.addStretch(1)

        self.badge_provider = StatusBadge("CHECKING")
        hdr.addWidget(self.badge_provider)

        self.badge_status = StatusBadge("IDLE")
        hdr.addWidget(self.badge_status)
        sc_layout.addLayout(hdr)

        self.lbl_exec_status = QLabel("Ready.")
        self.lbl_exec_status.setWordWrap(True)
        self.lbl_exec_status.setStyleSheet("font-size: 12px; font-weight: 600; color: #1E2229; border: none;")
        sc_layout.addWidget(self.lbl_exec_status)

        notice = QLabel(
            "Isolated temporary Chromium session (no personal profiles). Confirmation required before consequential actions."
        )
        notice.setWordWrap(True)
        notice.setStyleSheet(
            "background-color: #EEF2FF; color: #3730A3; border: 1px solid #C7D2FE; "
            "border-radius: 6px; padding: 6px 8px; font-size: 11px; font-weight: 600;"
        )
        sc_layout.addWidget(notice)
        root.addWidget(status_card)

        # ---------------- 2. Task Input & 3. Start/Stop Controls ---------------- #
        input_card = QFrame()
        input_card.setStyleSheet(self._card_style())
        input_card.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Maximum)
        ci_layout = QVBoxLayout(input_card)
        ci_layout.setContentsMargins(10, 8, 10, 8)
        ci_layout.setSpacing(8)

        lbl_task = QLabel("TASK INPUT")
        lbl_task.setStyleSheet(
            f"font-size: 11px; font-weight: 800; letter-spacing: 0.4px; color: {CLAY_TEXT_SECONDARY}; border: none;"
        )
        ci_layout.addWidget(lbl_task)

        self.txt_task = QPlainTextEdit()
        self.txt_task.setPlaceholderText(
            "Describe the browser task (e.g., Open https://example.com, read its page title and heading, and summarize it)..."
        )
        self.txt_task.setMinimumHeight(68)
        self.txt_task.setMaximumHeight(110)
        self.txt_task.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self.txt_task.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.txt_task.setStyleSheet(
            "QPlainTextEdit { background-color: #F8FAFC; color: #1E2229; border: 1px solid #CBD5E1; "
            "border-radius: 8px; padding: 8px; font-size: 13px; }"
        )
        ci_layout.addWidget(self.txt_task)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(10)

        self.btn_start = QPushButton("▶ Start Task")
        self.btn_start.setMinimumHeight(38)
        self.btn_start.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.btn_start.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_start.setStyleSheet(
            "QPushButton { background-color: #6366F1; color: #FFFFFF; border: 1px solid #4F46E5; "
            "border-bottom: 3px solid #3730A3; border-radius: 8px; font-weight: 700; padding: 6px 18px; }"
            "QPushButton:hover { background-color: #4F46E5; }"
            "QPushButton:disabled { background-color: #CBD5E1; border-color: #94A3B8; color: #64748B; }"
        )
        self.btn_start.clicked.connect(self.start_task)
        btn_row.addWidget(self.btn_start)

        self.btn_stop = QPushButton("■ Stop")
        self.btn_stop.setMinimumHeight(38)
        self.btn_stop.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.btn_stop.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_stop.setEnabled(False)
        self.btn_stop.setStyleSheet(
            "QPushButton { background-color: #EF4444; color: #FFFFFF; border: 1px solid #DC2626; "
            "border-bottom: 3px solid #B91C1C; border-radius: 8px; font-weight: 700; padding: 6px 18px; }"
            "QPushButton:hover { background-color: #DC2626; }"
            "QPushButton:disabled { background-color: #F1F5F9; border: 1px solid #DFE4F0; color: #94A3B8; }"
        )
        self.btn_stop.clicked.connect(self.stop_task)
        btn_row.addWidget(self.btn_stop)

        btn_row.addStretch(1)
        ci_layout.addLayout(btn_row)
        root.addWidget(input_card)

        # ---------------- 4. Final Result & 5. Live Activity Splitter ---------------- #
        splitter = QSplitter(Qt.Orientation.Vertical)
        splitter.setChildrenCollapsible(False)
        splitter.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

        # Final Result Card (prominent & readable)
        self.result_card = QFrame()
        self.result_card.setStyleSheet(self._card_style("#C7D2FE", "#A5B4FC"))
        res_layout = QVBoxLayout(self.result_card)
        res_layout.setContentsMargins(10, 8, 10, 8)
        res_layout.setSpacing(6)

        lbl_result = QLabel("FINAL RESULT")
        lbl_result.setStyleSheet(
            "font-size: 11px; font-weight: 800; letter-spacing: 0.4px; color: #4338CA; border: none;"
        )
        res_layout.addWidget(lbl_result)

        self.txt_result = QPlainTextEdit()
        self.txt_result.setReadOnly(True)
        self.txt_result.setPlaceholderText("The verified summary or response from the Browser Agent will appear here.")
        self.txt_result.setMinimumHeight(90)
        self.txt_result.setStyleSheet(
            "QPlainTextEdit { background-color: #F8FAFC; color: #0F172A; border: 1px solid #CBD5E1; "
            "border-radius: 8px; padding: 10px; font-size: 13px; }"
        )
        res_layout.addWidget(self.txt_result, 1)
        splitter.addWidget(self.result_card)

        # Live Activity Card (separate step stream)
        activity_card = QFrame()
        activity_card.setStyleSheet(self._card_style())
        act_layout = QVBoxLayout(activity_card)
        act_layout.setContentsMargins(10, 8, 10, 8)
        act_layout.setSpacing(6)

        lbl_activity = QLabel("LIVE ACTIVITY")
        lbl_activity.setStyleSheet(
            f"font-size: 11px; font-weight: 800; letter-spacing: 0.4px; color: {CLAY_TEXT_SECONDARY}; border: none;"
        )
        act_layout.addWidget(lbl_activity)

        self.txt_activity = QPlainTextEdit()
        self.txt_activity.setReadOnly(True)
        self.txt_activity.setPlaceholderText("Step-by-step browser execution activity appears here while running.")
        self.txt_activity.setMinimumHeight(80)
        self.txt_activity.setStyleSheet(
            "QPlainTextEdit { background-color: #F8FAFC; color: #334155; border: 1px solid #DFE4F0; "
            "border-radius: 8px; padding: 8px; font-family: 'Consolas', monospace; font-size: 11px; }"
        )
        act_layout.addWidget(self.txt_activity, 1)
        splitter.addWidget(activity_card)

        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 2)
        root.addWidget(splitter, 1)

    def refresh_provider_status(self) -> None:
        """Inspect optional package & API key readiness cleanly without crashing."""
        if not is_browser_use_available():
            self.badge_provider.set_state("WARNING", "PKG MISSING")
            self.badge_status.set_state("WARNING", "SETUP NEEDED")
            self.lbl_exec_status.setText("Optional `browser-use` package not installed.")
            if not self.txt_result.toPlainText().strip():
                self.txt_result.setPlainText(
                    "Install optional Browser Agent dependencies first:\n"
                    "  .\\.venv\\Scripts\\python.exe -m pip install -r requirements-browser-agent.txt"
                )
            return

        cfg = resolve_browser_llm_config()
        if cfg is None:
            self.badge_provider.set_state("WARNING", "KEY NEEDED")
            self.badge_status.set_state("WARNING", "API KEY NEEDED")
            self.lbl_exec_status.setText(
                "Waiting for a compatible LLM API key (Gemini, OpenAI, Anthropic, or Browser Use)."
            )
            self.txt_result.setPlainText(get_missing_api_key_message())
        else:
            self.badge_provider.set_state("OK", cfg.provider.upper())
            if self._worker is None or not self._worker.isRunning():
                self.badge_status.set_state("NORMAL", "IDLE")
                self.lbl_exec_status.setText(f"Ready using {cfg.display_label()} [{cfg.source}].")

    def _confirm_task_launch(self, task_text: str, provider_label: str) -> bool:
        """Require explicit user confirmation before launching browser automation."""
        preview = task_text if len(task_text) <= 220 else task_text[:217] + "..."
        reply = QMessageBox.question(
            self,
            "Confirm Browser Agent Task",
            (
                f"Launch an isolated Chromium browser session with {provider_label}?\n\n"
                f"Task:\n{preview}\n\n"
                "• Personal browser profiles and saved logins are NOT accessed.\n"
                "• Any consequential browser action inside the run will also prompt for confirmation."
            ),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.Yes,
        )
        return reply == QMessageBox.StandardButton.Yes

    @Slot()
    def start_task(self) -> None:
        """Validate configuration, obtain explicit confirmation, and start BrowserAgentWorker."""
        if self._worker is not None and self._worker.isRunning():
            return

        task_text = self.txt_task.toPlainText().strip()
        if not task_text:
            self.badge_status.set_state("WARNING", "EMPTY TASK")
            self.lbl_exec_status.setText("Please enter a browser task first.")
            return

        if not is_browser_use_available():
            self.refresh_provider_status()
            return

        cfg = resolve_browser_llm_config()
        if cfg is None:
            self.refresh_provider_status()
            return

        if not self._confirm_task_launch(task_text, cfg.display_label()):
            self.badge_status.set_state("NORMAL", "CANCELLED")
            self.lbl_exec_status.setText("Task cancelled before launch.")
            return

        self.txt_result.clear()
        self.txt_activity.clear()
        self.result_card.setStyleSheet(self._card_style("#C7D2FE", "#A5B4FC"))
        self.btn_start.setEnabled(False)
        self.btn_stop.setEnabled(True)
        self.badge_status.set_state("WARNING", "STARTING")
        self.lbl_exec_status.setText("Starting Browser Agent...")

        self._worker = BrowserAgentWorker(task_text, headless=False, parent=self)
        self._worker.sig_status_changed.connect(self._on_worker_status)
        self._worker.sig_log.connect(self._on_worker_log)
        self._worker.sig_confirmation_requested.connect(self._on_confirmation_requested)
        self._worker.sig_finished.connect(self._on_worker_finished)
        self._worker.start()

    @Slot()
    def stop_task(self) -> None:
        """Stop the active Browser Agent run cleanly."""
        if self._worker is not None and self._worker.isRunning():
            self.btn_stop.setEnabled(False)
            self.lbl_exec_status.setText("Stopping Browser Agent...")
            self._worker.request_stop()

    @Slot(str, str)
    def _on_worker_status(self, status_text: str, category: str) -> None:
        self.badge_status.set_state(category, status_text)
        self.lbl_exec_status.setText(f"Status: {status_text}")

    @Slot(str)
    def _on_worker_log(self, line: str) -> None:
        self.txt_activity.appendPlainText(line)

    @Slot(str, str, str)
    def _on_confirmation_requested(self, request_id: str, action_desc: str, target_url: str) -> None:
        """Show blocking GUI confirmation modal for consequential browser actions."""
        url_line = f"\nTarget URL: {target_url}" if target_url else ""
        reply = QMessageBox.question(
            self,
            "Confirm Consequential Browser Action",
            (
                "The Browser Agent wants to perform a consequential action:\n\n"
                f"{action_desc}{url_line}\n\n"
                "Allow this action to proceed?"
            ),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        approved = reply == QMessageBox.StandardButton.Yes
        self.txt_activity.appendPlainText(
            f"[CONFIRMATION] {'APPROVED' if approved else 'DENIED'}: {action_desc}"
        )
        if self._worker is not None:
            self._worker.submit_confirmation(request_id, approved)

    @Slot(bool, bool, str)
    def _on_worker_finished(self, success: bool, stopped: bool, output_text: str) -> None:
        self.btn_start.setEnabled(True)
        self.btn_stop.setEnabled(False)
        self.txt_result.setPlainText(output_text or "No output returned.")
        if stopped:
            self.result_card.setStyleSheet(self._card_style("#FDE68A", "#FCD34D"))
            self.lbl_exec_status.setText("Stopped by user.")
        elif success:
            self.result_card.setStyleSheet(self._card_style("#A7F3D0", "#34D399"))
            self.lbl_exec_status.setText("Task completed successfully.")
        else:
            self.result_card.setStyleSheet(self._card_style("#FECACA", "#FCA5A5"))
            self.lbl_exec_status.setText("Task did not complete (see Final Result and Live Activity).")

    def shutdown_agent(self) -> None:
        """Stop and wait cleanly for any running BrowserAgentWorker before window close."""
        if self._worker is not None and self._worker.isRunning():
            logger.info("Stopping active BrowserAgentWorker during shutdown...")
            self._worker.request_stop()
            self._worker.wait(3000)

    def closeEvent(self, event: QCloseEvent) -> None:
        self.shutdown_agent()
        super().closeEvent(event)
