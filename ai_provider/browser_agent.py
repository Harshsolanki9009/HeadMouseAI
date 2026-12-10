"""Isolated Browser Use agent integration for HeadMouseAI.

Provides an optional, decoupled wrapper around ``browser-use`` that:
- Launches an isolated ephemeral Chromium session (never accesses personal profiles).
- Resolves compatible LLM credentials securely from environment / .env / Windows Registry
  (Gemini, OpenAI, Anthropic, or Browser Use Cloud). Groq is intentionally not used
  as a default provider due to schema/tool-calling incompatibilities with browser-use 1.0.
- Enforces an explicit user confirmation gate for consequential browser actions.
- Supports responsive asyncio task cancellation (Stop) inside a background worker thread.
"""

from __future__ import annotations

import asyncio
import importlib.util
import logging
import os
import threading
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Optional, Tuple

from PySide6.QtCore import QThread, Signal

from utils.logger import logger

ConfirmationCallback = Callable[[str, str], bool]


@dataclass(frozen=True)
class BrowserLLMConfig:
    """Resolved non-secret description of an available Browser Agent LLM provider."""

    provider: str
    model: str
    api_key: str
    source: str
    env_var: str

    def display_label(self) -> str:
        return f"{self.provider} ({self.model})"


@dataclass(frozen=True)
class BrowserTaskResult:
    """Normalized execution summary returned after a Browser Agent run."""

    success: bool
    stopped: bool
    output: str
    errors: Tuple[str, ...] = ()
    steps: int = 0
    duration_seconds: float = 0.0


def is_browser_use_available() -> bool:
    """Return True when the optional ``browser_use`` package is installed."""
    return importlib.util.find_spec("browser_use") is not None


def _read_dotenv_value(var_names: Tuple[str, ...]) -> Optional[Tuple[str, str, str]]:
    """Read the first matching non-empty variable from local .env files."""
    candidates = (Path.cwd() / ".env", Path(__file__).resolve().parent.parent / ".env")
    for candidate in candidates:
        if not candidate.is_file():
            continue
        try:
            content = candidate.read_text(encoding="utf-8", errors="replace")
        except Exception:
            continue
        parsed: dict[str, str] = {}
        for raw_line in content.splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, val = line.split("=", 1)
            key = key.strip()
            val = val.strip().strip('"').strip("'")
            if val and not val.startswith("your_"):
                parsed[key] = val
        for name in var_names:
            if name in parsed:
                return name, parsed[name], f".env ({candidate.name})"
    return None


def _read_windows_registry_value(var_names: Tuple[str, ...]) -> Optional[Tuple[str, str, str]]:
    """Read user or system environment variables on Windows without modifying registry."""
    if os.name != "nt":
        return None
    try:
        import winreg
    except ImportError:
        return None

    locations = (
        (winreg.HKEY_CURRENT_USER, r"Environment", "Windows User Env"),
        (
            winreg.HKEY_LOCAL_MACHINE,
            r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment",
            "Windows System Env",
        ),
    )
    for root, subkey, label in locations:
        try:
            with winreg.OpenKey(root, subkey) as reg_key:
                for name in var_names:
                    try:
                        val, _ = winreg.QueryValueEx(reg_key, name)
                    except FileNotFoundError:
                        continue
                    if val and str(val).strip():
                        return name, str(val).strip(), label
        except Exception:
            continue
    return None


def _read_keyring_value(var_names: Tuple[str, ...]) -> Optional[Tuple[str, str, str]]:
    """Read stored credentials from Windows Credential Manager (keyring) without modifying them."""
    try:
        import keyring
    except ImportError:
        return None

    for service in ("HeadMouseAI", "HeadMouseAI_AI"):
        for name in var_names:
            for candidate_key in (name.lower(), name):
                try:
                    val = keyring.get_password(service, candidate_key)
                except Exception:
                    continue
                if val and str(val).strip():
                    return name, str(val).strip(), f"Windows Credential Manager ({service})"
    return None


def _resolve_first_credential(var_names: Tuple[str, ...]) -> Optional[Tuple[str, str, str]]:
    """Resolve the first configured secret across env, .env, Registry, and keyring."""
    for name in var_names:
        val = os.environ.get(name, "").strip()
        if val:
            return name, val, "Environment"

    dotenv_hit = _read_dotenv_value(var_names)
    if dotenv_hit:
        return dotenv_hit

    reg_hit = _read_windows_registry_value(var_names)
    if reg_hit:
        return reg_hit

    return _read_keyring_value(var_names)


def resolve_browser_llm_config() -> Optional[BrowserLLMConfig]:
    """Locate a compatible Browser Use LLM configuration without exposing keys.

    Provider priority (excludes Groq by design because live browser-use 1.0
    tool-calling tests failed against Groq models):
    1. Google Gemini (`GEMINI_API_KEY` or `GOOGLE_API_KEY`)
    2. OpenAI (`OPENAI_API_KEY`)
    3. Anthropic (`ANTHROPIC_API_KEY`)
    4. Browser Use Gateway (`BROWSER_USE_API_KEY`)
    """
    override_model = os.environ.get("HEADMOUSE_BROWSER_MODEL", "").strip()

    provider_specs = (
        ("Google Gemini", ("GEMINI_API_KEY", "GOOGLE_API_KEY"), "gemini-2.5-flash"),
        ("OpenAI", ("OPENAI_API_KEY",), "gpt-4.1-mini"),
        ("Anthropic", ("ANTHROPIC_API_KEY",), "claude-sonnet-4-20250514"),
        ("Browser Use Cloud", ("BROWSER_USE_API_KEY",), "bu-4.0"),
    )

    for provider_name, env_vars, default_model in provider_specs:
        hit = _resolve_first_credential(env_vars)
        if hit:
            env_name, secret, source = hit
            return BrowserLLMConfig(
                provider=provider_name,
                model=override_model or default_model,
                api_key=secret,
                source=source,
                env_var=env_name,
            )
    return None


def get_missing_api_key_message() -> str:
    """Return actionable setup instructions when no compatible LLM key is configured."""
    return (
        "No compatible Browser Agent API key is configured.\n\n"
        "Set one of the following environment variables (or add it to a local `.env` file) "
        "and reopen or retry:\n"
        "  • GEMINI_API_KEY (or GOOGLE_API_KEY) — Google Gemini\n"
        "  • OPENAI_API_KEY — OpenAI\n"
        "  • ANTHROPIC_API_KEY — Anthropic Claude\n"
        "  • BROWSER_USE_API_KEY — Browser Use Cloud\n\n"
        "Note: Your existing GROQ_API_KEY remains active for Voice Typing, "
        "but Groq is disabled as the Browser Agent default because live browser-use 1.0 "
        "tool-calling tests failed schema validation."
    )


def create_browser_use_llm(config: BrowserLLMConfig) -> Any:
    """Instantiate the matching browser-use 1.0 LLM wrapper for the resolved config."""
    from browser_use import ChatAnthropic, ChatBrowserUse, ChatGoogle, ChatOpenAI

    if config.provider == "Google Gemini":
        return ChatGoogle(config.model, api_key=config.api_key)
    if config.provider == "OpenAI":
        return ChatOpenAI(config.model, api_key=config.api_key)
    if config.provider == "Anthropic":
        return ChatAnthropic(config.model, api_key=config.api_key)
    if config.provider == "Browser Use Cloud":
        return ChatBrowserUse(config.model, api_key=config.api_key)
    raise ValueError(f"Unsupported Browser Agent provider: {config.provider}")


SAFETY_SYSTEM_INSTRUCTIONS = (
    "SAFETY POLICY (MANDATORY):\n"
    "1. You are running inside an isolated HeadMouseAI browser session.\n"
    "2. Operate read-only by default (navigating, reading, extracting, summarizing).\n"
    "3. BEFORE performing ANY consequential or state-changing action — including submitting any "
    "form, logging in, typing credentials/passwords, clicking confirm/purchase/checkout/pay/"
    "delete/send/publish, uploading or downloading files, or modifying external account data — "
    "you MUST call `confirm_consequential_action(action_description=..., target_url=...)`.\n"
    "4. If `confirm_consequential_action` returns 'DENIED', you MUST NOT perform that action and "
    "must immediately stop and report that the user declined the consequential action.\n"
    "5. Do not attempt to bypass authentication, CAPTCHAs, or security barriers."
)


def build_confirmation_tools(confirm_cb: ConfirmationCallback) -> Any:
    """Build a browser-use Tools registry enforcing user approval on consequential steps."""
    from browser_use.tools import ActionResult, Tools

    tools = Tools()

    @tools.action(
        "Request explicit approval from the human user before performing any consequential or "
        "state-changing browser action (submitting forms, logging in, entering credentials, "
        "making payments/purchases, deleting items, sending/posting content, uploading or "
        "downloading files, or changing settings). Returns APPROVED or DENIED."
    )
    async def confirm_consequential_action(action_description: str, target_url: str = "") -> Any:
        desc = (action_description or "Perform consequential browser action").strip()
        url = (target_url or "").strip()
        approved = await asyncio.to_thread(confirm_cb, desc, url)
        if approved:
            return ActionResult(extracted_content="APPROVED by user. You may proceed with this single action.")
        return ActionResult(
            extracted_content=(
                "DENIED by user. Do NOT execute this action. Stop and explain what was blocked awaiting confirmation."
            )
        )

    return tools


class _StepLogHandler(logging.Handler):
    """Forward browser_use agent step progress cleanly to UI without exposing secrets."""

    def __init__(self, emit_cb: Callable[[str], None]) -> None:
        super().__init__(level=logging.INFO)
        self._emit_cb = emit_cb

    def emit(self, record: logging.LogRecord) -> None:
        try:
            msg = record.getMessage().strip()
            if msg:
                self._emit_cb(msg)
        except Exception:
            pass


async def run_browser_agent_task(
    task: str,
    confirm_cb: ConfirmationCallback,
    *,
    llm_config: Optional[BrowserLLMConfig] = None,
    headless: bool = False,
    max_steps: int = 25,
    timeout_s: float = 300.0,
    on_agent_created: Optional[Callable[[Any], None]] = None,
    on_log: Optional[Callable[[str], None]] = None,
) -> BrowserTaskResult:
    """Execute one isolated Browser Use task asynchronously with cancellation support."""
    clean_task = (task or "").strip()
    if not clean_task:
        return BrowserTaskResult(
            success=False,
            stopped=False,
            output="Please enter a browser task before starting.",
            errors=("Empty task",),
        )

    if not is_browser_use_available():
        return BrowserTaskResult(
            success=False,
            stopped=False,
            output=(
                "Optional dependency `browser-use` is not installed.\n\n"
                "Install it into `.venv` via:\n"
                "  .\\.venv\\Scripts\\python.exe -m pip install -r requirements-browser-agent.txt"
            ),
            errors=("Missing browser-use package",),
        )

    config = llm_config or resolve_browser_llm_config()
    if config is None:
        return BrowserTaskResult(
            success=False,
            stopped=False,
            output=get_missing_api_key_message(),
            errors=("No compatible LLM API key configured",),
        )

    # Prevent browser-use from opening external Cloud OAuth prompts or sending telemetry
    os.environ.setdefault("BROWSER_USE_AUTO_LOGIN", "false")
    os.environ.setdefault("ANONYMIZED_TELEMETRY", "false")

    from browser_use import Agent, Browser

    llm = create_browser_use_llm(config)
    tools = build_confirmation_tools(confirm_cb)
    # Use a fresh ephemeral Chromium session (never touches personal Chrome/Edge profiles)
    browser = Browser("chromium", headless=headless, use_cloud=False)

    agent = Agent(
        clean_task,
        llm=llm,
        browser=browser,
        tools=tools,
        extend_system_message=SAFETY_SYSTEM_INSTRUCTIONS,
        judge=False,
    )
    if on_agent_created is not None:
        on_agent_created(agent)

    bu_logger = logging.getLogger("browser_use.agent")
    step_handler = _StepLogHandler(on_log) if on_log is not None else None
    if step_handler is not None:
        bu_logger.addHandler(step_handler)

    try:
        if on_log is not None:
            on_log("Browser session initialized. Executing agent steps...")
        history = await agent.run(max_steps=max_steps, timeout=timeout_s)
        final_text = history.final_result()
        errors = tuple(str(e) for e in (history.errors() or ()) if e)
        steps = int(history.number_of_steps())
        duration = float(history.total_duration_seconds())
        is_ok = bool(history.is_successful()) if final_text is not None or not errors else False
        output = str(final_text).strip() if final_text else (
            "Task finished with errors:\n" + "\n".join(errors) if errors else "Task finished with no output returned."
        )
        if on_log is not None:
            on_log(f"Finished in {steps} step(s) ({duration:.1f}s).")
        return BrowserTaskResult(
            success=is_ok,
            stopped=False,
            output=output,
            errors=errors,
            steps=steps,
            duration_seconds=duration,
        )
    except asyncio.CancelledError:
        if on_log is not None:
            on_log("Execution cancelled by user.")
        return BrowserTaskResult(
            success=False,
            stopped=True,
            output="Browser task stopped by user.",
            errors=(),
        )
    finally:
        if step_handler is not None:
            bu_logger.removeHandler(step_handler)
        try:
            await agent.close()
        except Exception as exc:
            logger.debug(f"Browser agent close notice: {exc}")


class BrowserAgentWorker(QThread):
    """Background Qt worker thread isolating asyncio Browser Use execution from GUI."""

    sig_status_changed = Signal(str, str)  # (status_label, state_category)
    sig_log = Signal(str)
    sig_confirmation_requested = Signal(str, str, str)  # (request_id, action_desc, target_url)
    sig_finished = Signal(bool, bool, str)  # (success, stopped, output_text)

    def __init__(self, task: str, *, headless: bool = False, parent: Any = None) -> None:
        super().__init__(parent)
        self._task = task
        self._headless = headless
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._main_task: Optional[asyncio.Task[Any]] = None
        self._agent: Any = None
        self._stop_requested = False
        self._state_lock = threading.Lock()
        self._pending_confirms: dict[str, tuple[threading.Event, list[bool]]] = {}

    def submit_confirmation(self, request_id: str, approved: bool) -> None:
        """Deliver user confirmation decision from GUI thread back to waiting worker."""
        with self._state_lock:
            entry = self._pending_confirms.get(request_id)
        if entry is not None:
            evt, holder = entry
            holder[0] = bool(approved)
            evt.set()

    def request_stop(self) -> None:
        """Request immediate cancellation of running browser automation and pending prompts."""
        with self._state_lock:
            self._stop_requested = True
            for evt, holder in self._pending_confirms.values():
                holder[0] = False
                evt.set()
            loop = self._loop
            task = self._main_task

        self.sig_status_changed.emit("STOPPING", "WARNING")
        if loop is not None and task is not None and not loop.is_closed():
            loop.call_soon_threadsafe(task.cancel)

    def _confirm_blocking(self, action_description: str, target_url: str) -> bool:
        with self._state_lock:
            if self._stop_requested:
                return False
            req_id = uuid.uuid4().hex
            evt = threading.Event()
            holder = [False]
            self._pending_confirms[req_id] = (evt, holder)

        self.sig_status_changed.emit("AWAITING CONFIRMATION", "WARNING")
        self.sig_confirmation_requested.emit(req_id, action_description, target_url)
        evt.wait()

        with self._state_lock:
            self._pending_confirms.pop(req_id, None)
            stopped = self._stop_requested

        if not stopped:
            self.sig_status_changed.emit("RUNNING", "ACTIVE")
        return bool(holder[0]) and not stopped

    def run(self) -> None:
        llm_cfg = resolve_browser_llm_config()
        if not is_browser_use_available():
            result = BrowserTaskResult(
                success=False,
                stopped=False,
                output=(
                    "Optional dependency `browser-use` is not installed.\n\n"
                    "Install it into `.venv` via:\n"
                    "  .\\.venv\\Scripts\\python.exe -m pip install -r requirements-browser-agent.txt"
                ),
            )
            self.sig_status_changed.emit("SETUP REQUIRED", "WARNING")
            self.sig_finished.emit(False, False, result.output)
            return

        if llm_cfg is None:
            msg = get_missing_api_key_message()
            self.sig_status_changed.emit("API KEY NEEDED", "WARNING")
            self.sig_finished.emit(False, False, msg)
            return

        self.sig_status_changed.emit("STARTING", "WARNING")
        self.sig_log.emit(f"Using provider: {llm_cfg.display_label()} [{llm_cfg.source}]")
        self.sig_log.emit("Launching isolated Chromium session (temporary profile)...")

        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        with self._state_lock:
            self._loop = loop

        async def _runner() -> BrowserTaskResult:
            with self._state_lock:
                self._main_task = asyncio.current_task()
                if self._stop_requested:
                    return BrowserTaskResult(success=False, stopped=True, output="Browser task stopped by user.")
            self.sig_status_changed.emit("RUNNING", "ACTIVE")
            return await run_browser_agent_task(
                self._task,
                self._confirm_blocking,
                llm_config=llm_cfg,
                headless=self._headless,
                on_agent_created=lambda ag: setattr(self, "_agent", ag),
                on_log=self.sig_log.emit,
            )

        try:
            result = loop.run_until_complete(_runner())
        except asyncio.CancelledError:
            result = BrowserTaskResult(success=False, stopped=True, output="Browser task stopped by user.")
        except Exception as exc:
            logger.error(f"BrowserAgentWorker failed: {exc}", exc_info=True)
            result = BrowserTaskResult(success=False, stopped=False, output=f"Browser Agent error: {exc}")
        finally:
            try:
                loop.run_until_complete(loop.shutdown_asyncgens())
            except Exception:
                pass
            loop.close()
            with self._state_lock:
                self._loop = None
                self._main_task = None

        if result.stopped:
            self.sig_status_changed.emit("STOPPED", "STOPPED")
        elif result.success:
            self.sig_status_changed.emit("COMPLETED", "OK")
        else:
            self.sig_status_changed.emit("ERROR", "ERROR")
        self.sig_finished.emit(result.success, result.stopped, result.output)
