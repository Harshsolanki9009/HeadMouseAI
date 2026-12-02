# HeadMouseAI — Windows Build and Packaging Guide

This document details the exact reproducible steps for building standalone executables and the official Windows installer.

---

## 1. Prerequisites

- **Host OS**: Windows 10/11 x64
- **Python**: 3.14 or 3.12 (64-bit) in `.venv`
- **PyInstaller**: 6.22+ (`pip install pyinstaller`)
- **Inno Setup**: Version 6.7+ (Install via `winget install --id JRSoftware.InnoSetup --source winget`)

---

## 2. Directory Structure Verification

Ensure all native model weights and binaries exist in `assets/`:
```
assets/
├── bin/
│   └── whisper/
│       ├── whisper-cli.exe         # AVX2 whisper.cpp binary
│       ├── whisper.dll
│       └── ggml-*.dll
├── icons/
│   ├── app_icon.ico
│   └── app_icon.png
└── models/
    ├── face_landmarker.task        # MediaPipe Face Landmarker model
    └── whisper/
        ├── ggml-base.bin           # Multilingual Whisper base model
        └── ggml-tiny.bin           # Multilingual Whisper tiny model
```

---

## 3. Step 1: Build Standalone Executable with PyInstaller

Run the optimized build specification:
```powershell
.venv\Scripts\activate
pyinstaller HeadMouseAI.spec --clean --noconfirm
```

This generates `dist/HeadMouseAI/`:
- `dist/HeadMouseAI/HeadMouseAI.exe`
- `dist/HeadMouseAI/_internal/` (All runtime dependencies, Qt6 plugins, and assets)

### Test the Standalone Build
Launch the executable directly from PowerShell to verify there are no missing DLLs or import errors:
```powershell
& "dist\HeadMouseAI\HeadMouseAI.exe"
```

---

## 4. Step 2: Create the Portable ZIP Package

To generate `dist/HeadMouseAI-Portable.zip`:
```powershell
Compress-Archive -Path "dist/HeadMouseAI/*" -DestinationPath "dist/HeadMouseAI-Portable.zip" -Force
```

---

## 5. Step 3: Compile the Inno Setup Windows Installer

Use the Inno Setup 6 command-line compiler (`ISCC.exe`):
```powershell
& "C:\Users\Admin\AppData\Local\Programs\Inno Setup 6\ISCC.exe" "installer/HeadMouseAI_Setup.iss"
```

This compiles:
- `dist/HeadMouseAI-Setup.exe` (Self-extracting wizard installer with LZMA2 ultra compression, desktop shortcuts, and uninstaller).

---

## 6. Checksum Verification

Calculate SHA-256 hashes for both release packages:
```powershell
Get-FileHash -Path "dist/HeadMouseAI-Setup.exe", "dist/HeadMouseAI-Portable.zip" -Algorithm SHA256
```
