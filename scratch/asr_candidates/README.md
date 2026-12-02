# Non-Whisper Offline ASR Candidate PoC & Benchmarks

> **Research Status:** Isolated evaluation ONLY. No candidate has been integrated into HeadMouseAI production Voice Engine (`voice_engine/`) yet.

## Hardware & Interpreter Tested
- **OS:** Microsoft Windows 10 Pro (`10.0.19045`, Build `19045`)
- **CPU:** Intel Core i3-6100 (`2` physical cores / `4` logical processors @ `3.70 GHz`, AVX2/FMA, no CUDA)
- **RAM:** `8 GB` (`7.92 GB` visible)
- **Interpreter:** Isolated `Python 3.14.5` (`win_amd64`) venv (`scratch/asr_candidates/.venv_poc/`)

## Candidate Sources, Licenses & Verified SHA-256 Checksums

| Candidate | Source Repository / URL | License | Verified Size | Checksum (SHA-256) |
|---|---|---|---|---|
| **Shruti Hindi** (`.cact`) | `udgamlabs/Shruti` (`shruti.cact`) + `Cactus-Compute/cactus` `4.2.2` DLL | Apache-2.0 | `28.18 MB` + `0.93 MB` DLL | `b189e954aaed4a9fd41acbad3ac05e486381e96325b22a4c695b9ea5153d7065` |
| **Shruti ONNX** (`hi/onnx`, `hi/onnx-int8`) | `udgamlabs/Shruti-ONNX` | Apache-2.0 | `30.60 MB` / `50.48 MB` | Logged in `download_models.py` run (`82aa655f...`, `b26a33ce...`, `777870e3...`) |
| **IndicConformer HI INT8** | `daxpatel235/sherpa-onnx-indicconformer-hi-ctc-int8` | MIT | `131.14 MB` | `model.int8.onnx`: `00da0b531b40ca5e85047d228be4737d3d2b2a7c3b02cb47b43c74a512a7db3e`<br>`tokens.txt`: `152e58dc9469feb8f74fb006245616ad7cd91b3f7a5ace72ec53f970db10c981` |
| **Vosk Small** (`hi-0.22`, `en-in-0.4`, `en-us-0.15`) | `https://alphacephei.com/vosk/models/` | Apache-2.0 | `42.40` / `35.83` / `39.30 MB` zips | `7c50a108...` / `20663dca...` / `30f26242...` |
| **Moonshine v2 Base EN Quantized** | `k2-fsa/sherpa-onnx` (`asr-models`) | MIT | `106.11 MB` archive (`134.94 MB` extracted) | `43232c1d...` |
| **Parakeet TDT-CTC 110M EN INT8** | `k2-fsa/sherpa-onnx` (`asr-models`) | CC-BY-4.0 | `99.50 MB` archive (`125.82 MB` extracted) | `17f94500...` |

## Reproducing the Benchmarks Locally

Model weights (`.onnx`, `.cact`, `.ort`, archives) and audio WAV files are excluded from Git. To reproduce cleanly:

```powershell
# 1. Create isolated venv (does not modify project .venv or requirements.txt)
py -3.14 -m venv scratch/asr_candidates/.venv_poc
scratch\asr_candidates\.venv_poc\Scripts\python.exe -m pip install -r scratch/asr_candidates/requirements_poc.txt

# 2. Download models + verify checksums + prepare 10 local 16kHz test WAVs
scratch\asr_candidates\.venv_poc\Scripts\python.exe scratch\asr_candidates\prepare_test_audio.py
scratch\asr_candidates\.venv_poc\Scripts\python.exe scratch\asr_candidates\download_models.py

# 3. Run all isolated candidate benchmarks (enforces OfflineGuard socket blocking)
scratch\asr_candidates\.venv_poc\Scripts\python.exe scratch\asr_candidates\run_all_benchmarks.py
scratch\asr_candidates\.venv_poc\Scripts\python.exe scratch\asr_candidates\poc_final_probes.py
```

See [docs/NON_WHISPER_ASR_BENCHMARK_REPORT.md](../../docs/NON_WHISPER_ASR_BENCHMARK_REPORT.md) for the complete analysis and provisional integration roadmap.
