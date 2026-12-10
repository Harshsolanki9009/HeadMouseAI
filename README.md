# HeadMouseAI — Hands-Free Vision Mouse & Accessibility Control

[![Platform](https://img.shields.io/badge/platform-Windows%2010%20%7C%2011%20(64--bit)-0078D6.svg)](https://www.microsoft.com/windows)
[![Python](https://img.shields.io/badge/python-3.12%20%7C%203.14-3776AB.svg)](https://www.python.org/)
[![GUI Framework](https://img.shields.io/badge/GUI-PySide6%20(Qt6)-41CD52.svg)](https://www.qt.io/)
[![Computer Vision](https://img.shields.io/badge/Vision-MediaPipe%20Face%20Landmarker-FF6F00.svg)](https://developers.google.com/mediapipe)
[![License](https://img.shields.io/badge/license-Apache%202.0-green.svg)](LICENSE)

> **Complete Hands-Free PC Control via Computer Vision, Facial Gestures, and Voice.**  
> HeadMouseAI provides **camera-based nose-tip head tracking**, eye-wink clicking and drag-and-drop, smile/eyebrow scroll and zoom, offline/cloud voice dictation, and an always-on-top Floating Control Panel.

---

## Key Capabilities

### 1. Hands-Free Vision Mouse & Facial Gestures
- **Nose-Tip Cursor Tracking**: Responsive desktop pointer control using MediaPipe Face Landmarker (`assets/models/face_landmarker.task`), neutral dead-zone filtering, and EMA/Kalman smoothing.
- **Independent Wink & Blink Clicks**:
  - **Left Eye Wink**: Triggers left click.
  - **Right Eye Wink**: Triggers right click.
  - **Natural Blink Suppression**: Bilateral blinks are automatically ignored to avoid false clicks.
- **Wink Stabilization & Hands-Free Drag**: Stabilizes cursor tremor during intentional clicks; holding a left wink drags items/text until released.
- **Hands-Free Scroll & Zoom**: Smile and eyebrow gestures toggle smooth vertical scrolling and zoom actions.

### 2. Floating HUD & InputCoordinator
- **Floating Control Panel**: Always-on-top Claymorphism control panel with compact/expanded views, dictation controls, cursor toggles, calibration/recenter triggers, and an emergency stop button.
- **InputOwnershipCoordinator**: Enforces strict mutual exclusion across `MANUAL`, `HEAD_MOUSE`, and `PAUSED` modes (`core/input_coordinator.py`) with safe hardware key/button release on transitions.
- **Global `F9` Emergency Stop**: Immediately halts cursor actuation, releases all held keys/mouse buttons, and resets input ownership.

### 3. Voice Control & Multilingual Dictation
- **Hybrid Cloud & Local STT**: Uses local `whisper.cpp` offline inference (`assets/bin/whisper/`) and optional Groq Cloud Whisper (`GROQ_API_KEY`) for English, Hindi, and Hinglish dictation and strict allowlisted voice commands.

### 4. Isolated Browser Agent (Optional)
- **Browser Use Integration**: Accessible from the `🌐 Browser Agent` header button (`gui/dialogs/browser_agent_dialog.py`, `ai_provider/browser_agent.py`), running tasks inside an isolated temporary Chromium session (personal browser profiles are never accessed).
- **Safety & Responsive Panel**: Separates Task Input, Execution Status, Live Activity, and Final Result, with explicit pre-launch and consequential-action confirmation prompts plus instant **Stop** cancellation.

---

## Hardware & Software Prerequisites

### Minimum Hardware
- **OS**: Windows 10 or Windows 11 (64-bit)
- **Processor**: Intel Core i3 (6th Gen or newer) / AMD Ryzen 3 or equivalent (no dedicated GPU required)
- **Memory**: 8 GB RAM
- **Camera**: Any standard 480p/720p USB webcam or built-in laptop webcam
- **Microphone**: Optional (only needed for voice dictation/commands)

### Software Requirements
- **Python**: **Python 3.12 or Python 3.14 (64-bit)** with `pip` and `venv`

---

## Complete Setup Instructions (Clean Windows Laptop)

### 1. Clone the Repository
```powershell
git clone https://github.com/Harshsolanki9009/HeadMouseAI.git
cd HeadMouseAI
```

### 2. Create and Activate a Virtual Environment
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```
*(If PowerShell blocks script execution, run `.\.venv\Scripts\activate.bat` in Command Prompt or `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` first.)*

### 3. Install Dependencies
```powershell
python -m pip install --upgrade pip
pip install -r requirements.txt
```

To also enable the optional **Browser Agent** (`browser-use`):
```powershell
pip install -r requirements-browser-agent.txt
```

### 4. Optional: Configure API Keys (Cloud STT & Browser Agent)
HeadMouseAI works 100% offline with local `whisper.cpp`.
- **Voice Typing (Optional Cloud STT):** Copy `.env.example` to `.env` and add `GROQ_API_KEY=gsk_...`, or enter it under **Settings -> Voice Engine Settings**.
- **Browser Agent (Optional):** Set one of `GEMINI_API_KEY` (or `GOOGLE_API_KEY`), `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, or `BROWSER_USE_API_KEY` in environment variables, `.env`, Windows Registry, or Windows Credential Manager (`keyring` service `HeadMouseAI`).
> **Security Note:** Never commit `.env` or `config.toml` with real keys to Git. Both files are excluded in `.gitignore`.

---

## Launching HeadMouseAI

From the activated virtual environment in `HeadMouseAI`:

```powershell
python app.py
```

To skip the startup splash screen:
```powershell
python app.py --no-splash
```

On first launch, HeadMouseAI automatically downloads the lightweight MediaPipe `face_landmarker.task` model (~3.8 MB) if not already cached in `assets/models/`.

---

## Controls & Shortcuts Reference

| Feature | Trigger / Hotkey | Behavior |
|---|---|---|
| **Toggle HeadMouse Control** | `F8` or `M` | Enables/disables physical OS cursor tracking from nose movement (disabled on startup for safety). |
| **Emergency Stop** | `F9` or `E` | Immediately stops HeadMouse actuation, releases held keys/buttons, and resets ownership. |
| **Calibrate Neutral Pose** | `C` | Sets your current head/face position as cursor neutral center. |
| **Reset Trackers** | `R` | Recenter/reset internal tracking baselines to defaults. |
| **Toggle Dictation** | `Ctrl+Shift+D` | Turns voice dictation ON or OFF. |
| **Left / Right Click** | Left / Right Eye Wink | Intentional single-eye wink triggers mouse click with stabilization. |
| **Drag & Drop** | Hold Left Wink (`>0.38s`) | Holds left mouse button while moving head; wink again to drop. |
| **Scroll / Zoom** | Smile / Smile + Eyebrows | Head tilt scrolls or zooms smoothly. |

---

## Verification & Automated Tests

Run the full automated test suite:
```powershell
pytest tests -q
```

---

## Troubleshooting

- **Camera Fails to Open or Frame is Blank**
  - Check Windows Settings -> Privacy & Security -> Camera and allow desktop apps access. Switch camera index (`0`, `1`) inside **Settings -> Camera Settings**.
- **PyAutoGUI FailSafe Triggered at Corner `(0, 0)`**
  - Move the mouse pointer slightly away from the top-left corner before enabling real mouse control.
- **Execution Policy Error When Activating `.venv` in PowerShell**
  - Use Command Prompt (`.\.venv\Scripts\activate.bat`) or run PowerShell command: `Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser`.

---

## License

Developed by **ACROPOLIANS** (`Harshsolanki9009`). Licensed under the [Apache License 2.0](LICENSE).
