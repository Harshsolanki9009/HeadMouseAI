"""Focused tests for the minimal isolated Browser Agent integration."""

from __future__ import annotations

import asyncio
from unittest.mock import MagicMock, patch

from PySide6.QtWidgets import QMessageBox

from ai_provider import browser_agent
from gui.dialogs.browser_agent_dialog import BrowserAgentDialog
from gui.main_window import MainWindow


def test_missing_keys_does_not_default_to_groq(monkeypatch):
    """When only GROQ_API_KEY exists, Browser Agent must report missing key instead of using Groq."""
    for name in ("GEMINI_API_KEY", "GOOGLE_API_KEY", "OPENAI_API_KEY", "ANTHROPIC_API_KEY", "BROWSER_USE_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("GROQ_API_KEY", "gsk_test_only_for_voice")
    monkeypatch.setattr(browser_agent, "_read_dotenv_value", lambda _names: None)
    monkeypatch.setattr(browser_agent, "_read_windows_registry_value", lambda _names: None)
    monkeypatch.setattr(browser_agent, "_read_keyring_value", lambda _names: None)

    cfg = browser_agent.resolve_browser_llm_config()
    assert cfg is None
    msg = browser_agent.get_missing_api_key_message()
    assert "GEMINI_API_KEY" in msg
    assert "OPENAI_API_KEY" in msg
    assert "Groq is disabled" in msg


def test_resolve_compatible_provider_keys(monkeypatch):
    """Gemini, OpenAI, Anthropic, and Browser Use keys resolve cleanly in priority order."""
    for name in ("GEMINI_API_KEY", "GOOGLE_API_KEY", "OPENAI_API_KEY", "ANTHROPIC_API_KEY", "BROWSER_USE_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(browser_agent, "_read_dotenv_value", lambda _names: None)
    monkeypatch.setattr(browser_agent, "_read_windows_registry_value", lambda _names: None)
    monkeypatch.setattr(browser_agent, "_read_keyring_value", lambda _names: None)

    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-openai")
    cfg = browser_agent.resolve_browser_llm_config()
    assert cfg is not None
    assert cfg.provider == "OpenAI"
    assert cfg.env_var == "OPENAI_API_KEY"

    monkeypatch.setenv("GEMINI_API_KEY", "gm-test-key")
    cfg2 = browser_agent.resolve_browser_llm_config()
    assert cfg2 is not None
    assert cfg2.provider == "Google Gemini"
    assert cfg2.env_var == "GEMINI_API_KEY"


def test_resolve_keyring_gemini_readonly(monkeypatch):
    """Saved keyring Gemini credential is read cleanly when env/.env/Registry are unset."""
    for name in ("GEMINI_API_KEY", "GOOGLE_API_KEY", "OPENAI_API_KEY", "ANTHROPIC_API_KEY", "BROWSER_USE_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(browser_agent, "_read_dotenv_value", lambda _names: None)
    monkeypatch.setattr(browser_agent, "_read_windows_registry_value", lambda _names: None)

    with patch("keyring.get_password", side_effect=lambda svc, usr: "AIza-fake-test" if svc == "HeadMouseAI" and usr == "gemini_api_key" else None):
        cfg = browser_agent.resolve_browser_llm_config()

    assert cfg is not None
    assert cfg.provider == "Google Gemini"
    assert "Windows Credential Manager" in cfg.source
    assert cfg.api_key == "AIza-fake-test"


def test_consequential_action_confirmation_tool():
    """Confirmation tool returns APPROVED or DENIED explicitly based on user response."""
    seen = []

    def approve_cb(desc: str, url: str) -> bool:
        seen.append((desc, url))
        return True

    def deny_cb(desc: str, url: str) -> bool:
        seen.append((desc, url))
        return False

    tools_ok = browser_agent.build_confirmation_tools(approve_cb)
    fn_ok = next(t.function for t in tools_ok.functions if t.name == "confirm_consequential_action")
    res_ok = asyncio.run(fn_ok("Submit checkout form", "https://shop.example/checkout"))
    assert "APPROVED" in (res_ok.extracted_content or "")
    assert seen[-1] == ("Submit checkout form", "https://shop.example/checkout")

    tools_no = browser_agent.build_confirmation_tools(deny_cb)
    fn_no = next(t.function for t in tools_no.functions if t.name == "confirm_consequential_action")
    res_no = asyncio.run(fn_no("Delete account", "https://app.example/settings"))
    assert "DENIED" in (res_no.extracted_content or "")


def test_run_browser_agent_uses_isolated_chromium_and_handles_missing_key(monkeypatch):
    """Running without compatible key returns clean setup message rather than crashing."""
    monkeypatch.setattr(browser_agent, "resolve_browser_llm_config", lambda: None)
    res = asyncio.run(browser_agent.run_browser_agent_task("Open example.com", lambda *_: True))
    assert not res.success
    assert "GEMINI_API_KEY" in res.output


def test_run_browser_agent_isolated_browser_mocked():
    """Verify isolated Browser('chromium', use_cloud=False) setup and step log + final output."""
    fake_cfg = browser_agent.BrowserLLMConfig(
        provider="Google Gemini",
        model="gemini-2.5-flash",
        api_key="gm-test",
        source="Windows Credential Manager (HeadMouseAI)",
        env_var="GEMINI_API_KEY",
    )
    fake_history = MagicMock()
    fake_history.final_result.return_value = "Example Domain"
    fake_history.errors.return_value = []
    fake_history.number_of_steps.return_value = 2
    fake_history.total_duration_seconds.return_value = 1.5
    fake_history.is_successful.return_value = True

    async def fake_run(max_steps=25, timeout=300.0):
        return fake_history

    async def fake_close():
        return None

    fake_agent = MagicMock()
    fake_agent.run = fake_run
    fake_agent.close = fake_close

    logs = []
    with patch("browser_use.Browser") as mock_browser_cls, \
         patch("browser_use.Agent", return_value=fake_agent) as mock_agent_cls, \
         patch("ai_provider.browser_agent.create_browser_use_llm", return_value="fake-llm"):
        res = asyncio.run(
            browser_agent.run_browser_agent_task(
                "Get h1 heading from https://example.com",
                lambda *_: True,
                llm_config=fake_cfg,
                headless=True,
                on_log=logs.append,
            )
        )

    assert res.success is True
    assert res.output == "Example Domain"
    assert res.steps == 2
    assert any("Browser session initialized" in line for line in logs)
    mock_browser_cls.assert_called_once_with("chromium", headless=True, use_cloud=False)
    assert mock_agent_cls.called


def test_browser_agent_dialog_separated_sections_and_responsive(qapp, monkeypatch):
    """BrowserAgentDialog cleanly separates Task Input, Status, Live Activity, and Final Result."""
    monkeypatch.setattr("gui.dialogs.browser_agent_dialog.resolve_browser_llm_config", lambda: None)
    dlg = BrowserAgentDialog()

    assert dlg.txt_task is not None
    assert dlg.btn_start.isEnabled()
    assert not dlg.btn_stop.isEnabled()
    assert dlg.txt_result is not None
    assert dlg.txt_activity is not None
    assert "API KEY NEEDED" in dlg.badge_status.text()
    assert "GEMINI_API_KEY" in dlg.txt_result.toPlainText()

    # Live activity and final result remain cleanly separated
    dlg._on_worker_log("Step 1: Opened https://example.com")
    dlg._on_worker_finished(True, False, "Title: Example Domain")
    assert "Step 1: Opened https://example.com" in dlg.txt_activity.toPlainText()
    assert "Step 1:" not in dlg.txt_result.toPlainText()
    assert dlg.txt_result.toPlainText() == "Title: Example Domain"

    # Dialog shrinks cleanly down to minimum size without violating bounds
    dlg.resize(460, 500)
    qapp.processEvents()
    assert dlg.width() == 460

    dlg.close()
    dlg.deleteLater()
    qapp.processEvents()


def test_browser_agent_dialog_confirmation_cancel_and_stop(qapp, monkeypatch):
    """Declining pre-execution confirmation prevents worker launch."""
    fake_cfg = browser_agent.BrowserLLMConfig(
        provider="Google Gemini",
        model="gemini-2.5-flash",
        api_key="gm-test",
        source="Windows Credential Manager (HeadMouseAI)",
        env_var="GEMINI_API_KEY",
    )
    monkeypatch.setattr("gui.dialogs.browser_agent_dialog.resolve_browser_llm_config", lambda: fake_cfg)

    dlg = BrowserAgentDialog()
    dlg.txt_task.setPlainText("Open https://example.com")
    with patch("gui.dialogs.browser_agent_dialog.QMessageBox.question", return_value=QMessageBox.StandardButton.No):
        dlg.start_task()

    assert "CANCELLED" in dlg.badge_status.text()
    assert dlg._worker is None
    dlg.close()
    dlg.deleteLater()
    qapp.processEvents()


def test_main_window_single_browser_agent_button_and_responsive_header(qapp):
    """MainWindow exposes one Browser Agent button without header overflow at minimum width."""
    with patch("core.camera.cv2.VideoCapture"), \
         patch("core.face_landmarker.tasks.vision.FaceLandmarker.create_from_options"), \
         patch("voice_engine.audio_capture.AudioRecorder.start"):
        win = MainWindow()
        win.resize(960, 680)
        qapp.processEvents()

        assert win.tabs.count() == 3
        assert hasattr(win, "btn_header_browser_agent")
        assert win.hdr_badge_voice.geometry().right() <= win.width()
        assert win._browser_agent_dialog is None

        win.btn_header_browser_agent.click()
        qapp.processEvents()

        assert win._browser_agent_dialog is not None
        assert win._browser_agent_dialog.isVisible()

        win.close()
        win.deleteLater()
        qapp.processEvents()
