# HeadMouseAI — Installation & Setup Guide

This guide covers all installation methods for HeadMouseAI on Windows 10 and Windows 11 (64-bit).

---

## System Requirements

- **Operating System**: Windows 10 (Build 19045 or higher) / Windows 11 (64-bit)
- **Processor**: Intel Core i3-6100 (2 physical cores / 4 threads @ 3.7 GHz) or equivalent AMD processor with AVX2 instruction support.
- **Memory**: 8 GB RAM minimum (HeadMouseAI baseline uses < 150 MB).
- **Graphics**: Intel HD Graphics 530 or better (DirectX 11 / OpenGL 3.3 support; no discrete GPU required).
- **Webcam**: Standard 720p or 1080p USB or integrated webcam (30 FPS or 60 FPS).
- **Microphone**: Standard built-in or USB microphone (16 kHz audio capture, optional).

---

## Method 1: Windows Installer (Recommended)

The easiest way to install HeadMouseAI with automatic desktop shortcuts and Start Menu integration.

1. Download **`HeadMouseAI-Setup.exe`** from the [GitHub Releases page](https://github.com/Harshsolanki9009/HeadMouseAI/releases).
2. Double-click `HeadMouseAI-Setup.exe`.
3. If Windows SmartScreen displays a warning, click **More info** -> **Run anyway**.
4. Follow the setup wizard instructions. By default, HeadMouseAI installs to:
   ```
   C:\Users\<YourUsername>\AppData\Local\Programs\HeadMouseAI
   ```
5. Leave **Create a desktop shortcut** checked if desired.
6. Click **Finish** to launch HeadMouseAI.

---

## Method 2: Portable ZIP (No Installation Required)

Ideal for shared school/work computers, USB flash drives, or systems without administrator rights.

1. Download the Portable ZIP from [GitHub Releases](https://github.com/Harshsolanki9009/HeadMouseAI/releases).
2. Right-click the ZIP archive and select **Extract All...** to a folder of your choice (e.g. `C:\HeadMouseAI`).
3. Open the extracted folder.
4. Double-click **`HeadMouseAI.exe`** to start immediately.
5. All settings and models are contained within the folder.

---

## Method 3: Running from Source (Developer Setup)

To develop, customize, or contribute to HeadMouseAI:

### 1. Prerequisites
- **Python**: 3.12 or 3.14 (64-bit) with `pip` installed.
- **Git for Windows**: [https://git-scm.com/download/win](https://git-scm.com/download/win)

### 2. Clone and Setup Environment
```powershell
# Clone the repository
git clone https://github.com/Harshsolanki9009/HeadMouseAI.git
cd HeadMouseAI

# Create virtual environment
python -m venv .venv

# Activate virtual environment
.venv\Scripts\activate

# Upgrade pip and install wheel
pip install --upgrade pip setuptools wheel

# Install all project dependencies
pip install -r requirements.txt
```

### 3. Configure Groq API Key (Optional for Cloud STT)
If you wish to use optional Groq Cloud Whisper STT:
```powershell
copy .env.example .env
```
Open `.env` in Notepad and add your personal key:
```ini
GROQ_API_KEY=gsk_your_groq_key_here
```

### 4. Run HeadMouseAI
```powershell
python app.py
```

---

## Post-Installation Verification

1. When HeadMouseAI opens, verify that the status indicators display cleanly on the dashboard.
2. Position yourself centered 50–70 cm in front of the webcam.
3. Open the **Head Mouse** tab and click **Start Tracking** to begin facial landmark detection.
4. Press **`F8`** to arm physical mouse control when ready.
5. Press **`F9`** at any time for the instant Emergency Stop.
