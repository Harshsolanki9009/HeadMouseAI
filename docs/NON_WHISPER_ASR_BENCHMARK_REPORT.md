# HeadMouseAI — Non-Whisper Offline Speech Recognition Benchmark Report

> **Document Status:** Research & Proof-of-Concept Evaluation (`v0.1`)  
> **Production Integration Status:** **PROVISIONAL ONLY — NOT YET INTEGRATED INTO PRODUCTION.** Phase 5 production integration has **not** started; the active HeadMouseAI Voice Engine remains unchanged on `voice_engine/whisper_backend.py`.  
> **Target Environment Measured:** Microsoft Windows 10 Pro (`10.0.19045`, Build `19045`), Intel Core i3-6100 (`2` physical cores / `4` logical processors @ `3.70 GHz`, AVX2/FMA, no CUDA), `8 GB` RAM (`7.92 GB` visible), active interpreter `Python 3.14.5` (`win_amd64`).

---

## 1. Executive Summary

An isolated, offline-verified proof of concept evaluated five non-Whisper ASR architectures (`12` candidate configurations) against the local `whisper.cpp` baseline (`ggml-base.bin` via `whisper-server.exe -bs 1 -bo 1 -t 2`) across `10` standardized `16 kHz` mono PCM clips covering English, Indian-accented English, Devanagari Hindi, and Hinglish.

- **Local Whisper Baseline Failed Quality & Latency Targets:** Even as a persistent greedy server, `ggml-base.bin` averaged **`12,439.9 ms` (`RTF=2.363`)** per clip, timed out twice at **`>45,000 ms`** (`repo_hinglish_sapi`, `human_hi_long`), emitted wrong scripts (Urdu on Hindi, Tamil on spliced Hinglish), and hallucinated `'15 Sudakh Subhat , 29 KM'` on a `5.44s` human Hindi clip.
- **No Single Non-Whisper Model Excels Across All Three Languages Simultaneously:**
  - **Moonshine v2 Base EN Quantized (`sherpa-onnx`, MIT):** **`387.7 ms`** avg (`RTF=0.062`), **`0.000` English WER / `0.071` Indian-English WER**, full punctuation & capitalization, **`373.7 MB` Peak RAM** — *cannot transcribe Hindi (`''` / garbled).*
  - **AI4Bharat IndicConformer Hindi CTC INT8 (`sherpa-onnx`, MIT):** **`934.6 ms`** avg (`RTF=0.136`), **`0.233` Human Hindi WER / `0.079` CER** — *contains `257` Devanagari tokens only (`0` Latin tokens), so English outputs Devanagari transliteration.*
  - **Shruti Hindi (`shruti.cact`, `cactus` W4A8, Apache-2.0):** **`558.1 ms`** cold start, **`114.6 MB` Peak RAM**, **`642–756 ms` warm (`t=2`)**, inline Devanagari+Latin code-switching, `1s`-chunk streaming, and `keywords=` vocabulary biasing — *weaker on pure human Hindi (`WER=0.542–0.833`) and emits zero punctuation.*
  - **Vosk (`hi-0.22`, `en-in-0.4`, `en-us-0.15`, Apache-2.0):** Disqualified due to **`5/10`** repeated-run stability on Hindi, **`5,926.6 ms`** Hindi avg latency (`RTF=0.974`), and **`0.524`** Indian-English WER.
- **Provisional Architecture Selected (Unimplemented):** **Explicit User-Mode Routing** inside HeadMouseAI’s existing Language Selector (not unreliable acoustic auto-LID):
  - **English (`en`):** Moonshine v2 Base EN Quantized (`sherpa-onnx`)
  - **Hindi (`hi`):** IndicConformer Hindi INT8 (`sherpa-onnx`)
  - **Hinglish / Code-Switched (`hinglish`):** Shruti Hindi (`shruti.cact` via `cactus` with command/user `keywords=` biasing)

---

## 2. Candidate Models, Architectures, Licenses & Python 3.14 Compatibility

All dependencies installed and imported cleanly inside an isolated experimental `Python 3.14.5 (win_amd64)` virtual environment (`scratch/asr_candidates/.venv_poc/`) without touching the production `.venv` or root `requirements.txt`.

| Candidate | Architecture | License | PyPI / Runtime (`cp314 win_amd64`) | Disk Size |
| :--- | :--- | :--- | :--- | :---: |
| **Shruti Hindi (`shruti.cact`)** | Cactus Whistle (`55M`, 8 enc + 8 dec, width `512`, W4A8 4-bit, `+714` Devanagari pieces) | `Apache-2.0` | `cactus-compute==4.3.1` + `libcactus.dll` (`0.93 MB`) | `28.18 MB` + `0.93 MB` DLL |
| **Shruti ONNX (`onnx-int8` / `4bit`)** | Cactus Whistle ONNX (`frontend`/`encoder`/`decoder`) | `Apache-2.0` | `shruti-onnx==0.2.0`, `onnxruntime==1.32.0` | `50.48 MB` (`int8`) / `30.60 MB` (`4bit`) |
| **IndicConformer HI INT8** | AI4Bharat Conformer-CTC Large (CTC head sliced to 256 HI BPE + `<blk>`, dynamic `int8`) | `MIT` | `sherpa-onnx==2.0.3` (`cp314-win_amd64`) | `131.14 MB` |
| **Moonshine v2 Base EN** | Variable-length Transformer Enc–Dec (`encoder_model.ort` + `decoder_model_merged.ort`) | `MIT` | `sherpa-onnx==2.0.3` (`from_moonshine_v2`) | `134.94 MB` |
| **Parakeet TDT-CTC 110M EN** | NVIDIA FastConformer/TDT-CTC (`int8` ONNX) | `CC-BY-4.0` | `sherpa-onnx==2.0.3` (`from_nemo_ctc`) | `125.82 MB` |
| **Vosk Small (`hi` / `en-in` / `en-us`)** | Kaldi TDNN/chain acoustic + WFST n-gram LM | `Apache-2.0` | `vosk==0.3.45` (`libvosk.dll`) + `srt==3.5.3` | `78.28` / `54.07` / `67.61 MB` |

*(Dolphin Base INT8 supports 40 Eastern languages without English; Meta Omnilingual 300M `tar.bz2` asset URL returned HTTP 404 on `asr-models`.)*

---

## 3. Standardized Test Corpus (`10` Clips in `test_audio/manifest.json`)

1. **Repo Existing Clips (`scratch/test_audio/`):** `repo_english` (`5.01s`), `repo_hindi_sapi` (`5.31s`), `repo_hinglish_sapi` (`4.67s`) — note that `hindi_sample.wav` and `hinglish_sample.wav` were originally synthesized via US-English Windows SAPI reading Romanized spellings, with known reference strings from `scratch/test_real_audio_triplet.py`.
2. **Longer Continuous English Dictation:** `sapi_en_dictation_long` (`9.73s`).
3. **Genuine Human Speech (`fixie-ai/common_voice_17_0` test split):**
   - Hindi: `human_hi_short` (`9.61s`, `'पत्रिका: रंगकर्म की फिक्र'`), `human_hi_loanword` (`5.44s`, `'मैं तुम्हें तुम्हारे होमवर्क के साथ मदद करना चाहता हूँ।'`), `human_hi_long` (`5.26s`, `'एंजेलो मैथ्यूज श्रीलंका के टेस्ट, वनडे कप्तान बने'`).
   - Indian-English: `human_en_in_1` (`5.33s`, `"It might be in this writer's top ten!"`), `human_en_in_2` (`3.85s`, `'A Remixed and Remastered edition of Sluggo!'`).
   - Spliced Human Hinglish: `human_hinglish_spliced` (`13.71s`, concatenating `human_hi_short` + `250 ms` gap + `human_en_in_2`).

---

## 4. Measured Hardware Performance, Offline Verification & WER/CER Results

Every non-Whisper candidate ran in its own fresh subprocess with [OfflineGuard](file:///C:/Users/Admin/HeadMouseAI/scratch/asr_candidates/offline_guard.py) blocking outbound sockets (`socket.socket` / `create_connection`), `HF_HUB_OFFLINE=1`, and `CACTUS_TELEMETRY=0`. All completed runs logged **`0` blocked outbound network attempts**. Latency & Peak RAM were measured with `time.perf_counter()` and `psutil` (`peak_wset`), and each clip ran twice back-to-back to verify determinism.

| Candidate | Cold Load (ms) | Avg Warm (ms) | Avg RTF | Avg Sys CPU% | Peak RAM (MB) | Repeatability | EN WER/CER | EN-IN WER/CER | HI Human WER/CER | Hinglish WER/CER |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Whisper `ggml-base` (srv, `bs=1,t=2`)** | `855.5` | `12,439.9`* | `2.363` | `39.5%` | `257.6` | `10/10` | `0.000 / 0.000` | `0.198 / 0.101` | `1.000 / 0.941` | `1.000 / 0.947` |
| **Moonshine v2 Base EN (`t=2`)** | `3,159.8` | **`387.7`** | **`0.062`** | `56.5%` | `373.7` | `10/10` | **`0.000 / 0.000`** | **`0.071 / 0.036`** | `1.250 / 1.042` | `0.750 / 0.566` |
| **Parakeet 110M EN INT8 (`t=2`)** | `9,920.7` | `534.8` | `0.077` | `40.7%` | `404.5` | `10/10` | **`0.000 / 0.000`** | **`0.071 / 0.024`** | `1.083 / 0.963` | `0.481 / 0.283` |
| **IndicConformer HI INT8 (`t=2`)** | `2,483.4` | `934.6` | `0.136` | `48.0%` | `445.3` | `10/10` | `1.065 / 0.909` | `1.071 / 0.855` | **`0.233 / 0.079`** | `0.864 / 0.717` |
| **Shruti Cactus (`t=2`, `auto`)** | **`558.1`** | `756.0` | `0.118` | `43.5%` | **`114.6`** | `10/10` | `0.082 / 0.026` | **`0.071 / 0.012`** | `0.833 / 0.556` | `0.830 / 0.458` |
| **Shruti Cactus (`t=2`, `hi`)** | `684.4` | `1,186.0` | `0.182` | `37.4%` | `114.7` | `10/10` | `0.082 / 0.026` | `1.000 / 0.754` | `0.542 / 0.285` | `0.830 / 0.589` |
| **Shruti Cactus (`t=2`, `en`)** | `400.5` | `642.2` | `0.098` | `47.3%` | `114.9` | `10/10` | `0.082 / 0.026` | `0.071 / 0.012` | `1.167 / 1.056` | `0.693 / 0.331` |
| **Shruti Cactus (`t=0`, auto threads)** | `404.8` | `620.4` | `0.097` | `80.8%` | `114.9` | `10/10` | `0.082 / 0.026` | `0.071 / 0.012` | `0.833 / 0.556` | `0.830 / 0.458` |
| **Shruti ONNX (`int8`, `t=2`)** | `3,111.9` | `620.4` | `0.097` | `58.2%` | `306.3` | `10/10` | `0.082 / 0.026` | `0.071 / 0.012` | `0.958 / 0.583` | `0.830 / 0.458` |
| **Shruti ONNX (`4bit`, `t=2`)** | `3,882.9` | `710.8` | `0.112` | `56.9%` | `638.0` | `10/10` | `0.082 / 0.026` | `0.071 / 0.012` | `0.833 / 0.562` | `0.830 / 0.458` |
| **Vosk `hi-0.22`** | `1,471.6` | `5,926.6` | `0.974` | `18.7%` | `288.8` | **`5/10`** | `1.000 / 0.908` | `1.000 / 0.909` | `0.383 / 0.177` | `0.955 / 0.777` |
| **Vosk `en-in-0.4`** | `1,102.5` | `2,458.2` | `0.381` | `22.4%` | `182.1` | `9/10` | `0.065 / 0.029` | `0.524 / 0.256` | `1.250 / 1.140` | `0.795 / 0.483` |
| **Vosk `en-us-0.15`** | `757.5` | `2,925.9` | `0.492` | `22.6%` | `218.7` | `8/10` | `0.000 / 0.000` | `0.738 / 0.363` | `1.617 / 1.209` | `1.061 / 0.518` |

*\*Whisper baseline timed out (`>45,000 ms`) on `repo_hinglish_sapi` and `human_hi_long`; capped at `45,000 ms` in averages.*

### Key Qualitative & Streaming Observations

1. **Streaming Latency:** In `1s`-chunk streaming (`Whistle.stream`) on `sapi_en_dictation_long` (`9.73s`), Shruti committed progressive words every second (`pass_ms` scaling `301.2 ms` → `1,280.3 ms`; final chunk `1,014.5 ms`, `stop()` `0.0 ms`). Vosk reported `speech_end_to_final_ms = 18.8–146.4 ms`, yet total per-clip CPU time was `2.46–5.93s`.
2. **Shruti Keyword Biasing ([poc_final_probes.py](file:///C:/Users/Admin/HeadMouseAI/scratch/asr_candidates/poc_final_probes.py)):** Passing domain `keywords=['HeadMouseAI', 'homework', ...]` turned `'मैं... होंगा किसका...'` into **`'महत्व उम्मीद तुम्हारे homework के साथ मदद करना चाहता हूँ'`**, `'head mouse a eye'` into `'headmouseai'`, and `'an genome refused...'` into `'angelo mathews sri lanka...'`.
3. **Combined Multi-Model RAM (`i3-6100`, 8 GB RAM):**
   - `Shruti.cact` alone: `90.3 MB` RSS (`114.6 MB` peak)
   - `Shruti.cact` + `IndicConformer HI`: `278.1 MB` RSS
   - All three (`Shruti.cact` + `IndicConformer HI` + `Moonshine v2 Base EN`): `432.9 MB` RSS (`591.6 MB` peak)
4. **Why Unsupervised Auto-LID Clause Routing Was Rejected:** Silence-gap splitting + Shruti language detection scored **`WER=0.818`** on `human_hinglish_spliced` (`split_sec=0.96`, tiny breath fragment triggered `"ह"`, second segment stayed `"hi"`).

---

## 5. Limitations Honestly Documented

1. **No Single Perfect Hinglish Engine Yet:** Shruti `55M` struggles on noisy/complex pure Hindi (`CER=0.285–0.556`) and lacks punctuation; IndicConformer emits zero English Latin tokens; Moonshine/Parakeet handle English only.
2. **Test Set Constraints:** While `6` clips came from real human `Common Voice 17` recordings, noisy live microphone dictation alongside concurrent 30 FPS MediaPipe `VisionWorker` face-mesh tracking on this specific `i3-6100` remains to be soak-tested during Phase 5.
3. **Cold Startup of Parakeet (`9.9s`) vs. Moonshine v2 (`3.16s`):** Moonshine v2 Base EN was preferred over Parakeet 110M because both achieved `0.000` EN / `0.071` EN-IN WER while Moonshine loaded `3x` faster (`3.16s`) and transcribed `28%` faster (`387.7 ms` vs `534.8 ms`).

---

## 6. Provisional Architecture & Integration Roadmap (Not Yet Implemented)

> **Important:** None of the changes below have been applied yet. Current production code still uses `voice_engine/whisper_backend.py`.

When Phase 5 begins, integrate the provisional **mode-selected offline engine** (`<= 2` CPU threads capped for `VisionWorker` isolation):
- **Selected `en`:** `Moonshine v2 Base EN` (`sherpa-onnx`)
- **Selected `hi`:** `IndicConformer HI INT8` (`sherpa-onnx`)
- **Selected `hinglish` / fallback:** `Shruti Hindi` (`shruti.cact` via `cactus` with `CACTUS_TELEMETRY=0`, `HF_HUB_OFFLINE=1`, `set_threads(2)`, `keywords=` populated from `CommandEngine` + custom vocabulary)

### Target Files for Future Phase 5 Integration
1. **`voice_engine/asr_backend.py` (new) & `voice_engine/whisper_backend.py`:** Introduce `OfflineASRManager` abstracting Moonshine v2 (`en`), IndicConformer (`hi`), and Shruti (`hinglish`/fallback), keeping `<= 2` threads and lazy loading (`<= ~450 MB` RAM). Keep legacy Whisper files untouched until all integration tests pass.
2. **`voice_engine/voice_worker.py` & `gui/main_window.py`:** Replace direct `WhisperBackend` + `whisper.groq_client` coupling with `OfflineASRManager`, pass `float32` `16 kHz` buffers directly without temp WAVs, add graceful model shutdown on exit, and stream partial Hinglish transcripts if enabled.
3. **`voice_engine/audio_capture.py` & `voice_engine/text_injector.py`:** Vectorize `HighPassFilter.process`, wire `max_speech_duration_s`, clamp `15x` gain spikes, replace cross-thread `QApplication.activeWindow()` with Win32 `GetForegroundWindow()`, and add inter-utterance spacing for unpunctuated Hinglish/Hindi chunks.
4. **`config/settings.py`, `gui/widgets/settings_tab.py`, `utils/resource.py`, `HeadMouseAI.spec`, `requirements.txt`:** Add `assets/models/asr/` packaging (`collect_all('sherpa_onnx')` + `libcactus.dll` bundling) and updated voice engine UI options while preserving all head tracking, blink/wink, drag, scroll, zoom, HUD, `InputCoordinator`, and `F9` safety systems.
