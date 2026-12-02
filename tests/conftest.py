"""Pytest configuration and test isolation fixtures for HeadMouseAI."""

import gc
import pytest
import config.settings


@pytest.fixture(scope="session", autouse=True)
def preserve_user_config_toml():
    """Backup user's local config.toml across the test session so tests never corrupt settings."""
    cfg_path = config.settings.SETTINGS_FILE
    backup_bytes = cfg_path.read_bytes() if cfg_path.is_file() else None
    yield
    if backup_bytes is not None:
        try:
            cfg_path.write_bytes(backup_bytes)
        except Exception:
            pass


@pytest.fixture(autouse=True)
def isolate_test_settings():
    """Ensure each test runs against deterministic factory defaults independent of local config.toml."""
    config.settings._settings = config.settings.AppSettings(
        eye_blink=config.settings.EyeBlinkSettings(drag_enabled=True)
    )
    yield
    config.settings._settings = None


@pytest.fixture(scope="session")
def qapp():
    """Ensure a singleton QApplication instance exists for GUI tests."""
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


def pytest_sessionfinish(session, exitstatus):
    """Ensure clean Qt widget and MediaPipe teardown before Python finalizes."""
    try:
        from PySide6.QtWidgets import QApplication
        app = QApplication.instance()
        if app:
            for w in list(app.topLevelWidgets()):
                try:
                    w.close()
                    w.deleteLater()
                except Exception:
                    pass
            app.processEvents()
            gc.collect()
            app.processEvents()
    except Exception:
        pass
