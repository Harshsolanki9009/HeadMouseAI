"""Unified non-Whisper offline ASR backend foundation for HeadMouseAI.

Provides CPU-only, network-free speech recognition via three dedicated engines:
- English ('en'): Moonshine v2 Base EN Quantized (sherpa-onnx)
- Hindi ('hi'): AI4Bharat IndicConformer Hindi CTC INT8 (sherpa-onnx)
- Hinglish ('hinglish'): Shruti Hindi (Cactus Whistle W4A8 via libcactus.dll)

Note: This module is Milestone 1 foundation only and does not alter
VoiceWorker, WhisperBackend, or active production audio/UI pipelines.
"""

from __future__ import annotations

import io
import os
import threading
import time
import wave
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any, Dict, Iterable, Optional, Sequence, Tuple

import numpy as np
import psutil

from utils.logger import logger
from utils.resource import get_asr_model_dir

SUPPORTED_LANGUAGES: Tuple[str, ...] = ("en", "hi", "hinglish")
TARGET_SAMPLE_RATE = 16000
MAX_INFERENCE_THREADS = 2

# Cactus native engine uses process-global C state; serialize all Cactus operations.
_CACTUS_GLOBAL_LOCK = threading.RLock()


class OfflineASRBackendError(Exception):
    """Raised when an offline ASR backend cannot initialize or execute."""


def _clamp_threads(threads: int) -> int:
    return min(MAX_INFERENCE_THREADS, max(1, int(threads)))


def _resample_to_16k(samples: np.ndarray, sample_rate: int) -> np.ndarray:
    """Resample 1D float32 audio linearly to 16 kHz when source rate differs."""
    if sample_rate <= 0:
        raise ValueError(f"Invalid sample rate: {sample_rate}")
    if sample_rate == TARGET_SAMPLE_RATE or samples.size == 0:
        return np.ascontiguousarray(samples, dtype=np.float32)
    n_out = int(round(samples.size * float(TARGET_SAMPLE_RATE) / float(sample_rate)))
    if n_out <= 0:
        return np.zeros(0, dtype=np.float32)
    x_old = np.linspace(0.0, 1.0, samples.size, endpoint=False)
    x_new = np.linspace(0.0, 1.0, n_out, endpoint=False)
    return np.ascontiguousarray(np.interp(x_new, x_old, samples), dtype=np.float32)


def prepare_audio_samples(
    samples: Any,
    sample_rate: int = TARGET_SAMPLE_RATE,
) -> np.ndarray:
    """Validate and normalize waveform array into contiguous 16 kHz mono float32."""
    if samples is None:
        raise ValueError("Audio samples are None")
    arr = np.asarray(samples, dtype=np.float32)
    if arr.size == 0:
        raise ValueError("Empty audio buffer")
    if arr.ndim == 2:
        arr = np.mean(arr, axis=1, dtype=np.float32)
    elif arr.ndim != 1:
        raise ValueError(f"Expected 1D/2D audio array, got shape {arr.shape}")
    if not np.all(np.isfinite(arr)):
        raise ValueError("Audio buffer contains NaN or Inf values")
    # Clamp integer-like unnormalized ranges only if caller accidentally gave [-32768, 32767]
    max_abs = float(np.max(np.abs(arr)))
    if max_abs > 1.5:
        if max_abs <= 32768.0:
            arr = arr / 32768.0
        else:
            raise ValueError(f"Audio amplitude out of normalized range (max={max_abs:.2f})")
    return _resample_to_16k(arr, int(sample_rate))


def decode_wav_bytes(wav_bytes: bytes) -> np.ndarray:
    """Decode standard PCM WAV bytes (8/16/24/32-bit mono/stereo) into 16 kHz mono float32."""
    if not isinstance(wav_bytes, (bytes, bytearray)) or len(wav_bytes) < 44:
        raise ValueError("Empty or truncated WAV byte stream (< 44 bytes)")
    if wav_bytes[:4] != b"RIFF" or wav_bytes[8:12] != b"WAVE":
        raise ValueError("Invalid WAV header (expected RIFF/WAVE)")

    try:
        with wave.open(io.BytesIO(wav_bytes), "rb") as wf:
            channels = wf.getnchannels()
            sampwidth = wf.getsampwidth()
            rate = wf.getframerate()
            n_frames = wf.getnframes()
            raw = wf.readframes(n_frames)
    except wave.Error as exc:
        raise ValueError(f"Malformed WAV audio: {exc}") from exc

    if channels <= 0 or rate <= 0 or n_frames <= 0 or not raw:
        raise ValueError("WAV contains zero audio frames")

    if sampwidth == 1:
        pcm = (np.frombuffer(raw, dtype=np.uint8).astype(np.float32) - 128.0) / 128.0
    elif sampwidth == 2:
        pcm = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
    elif sampwidth == 3:
        b = np.frombuffer(raw, dtype=np.uint8).reshape(-1, 3).astype(np.int32)
        signed = (b[:, 0] | (b[:, 1] << 8) | (b[:, 2] << 16))
        signed = np.where(signed & 0x800000, signed - 0x1000000, signed)
        pcm = signed.astype(np.float32) / 8388608.0
    elif sampwidth == 4:
        pcm = np.frombuffer(raw, dtype="<i4").astype(np.float32) / 2147483648.0
    else:
        raise ValueError(f"Unsupported WAV sample width: {sampwidth} bytes")

    if channels > 1:
        pcm = pcm.reshape(-1, channels).mean(axis=1, dtype=np.float32)
    return prepare_audio_samples(pcm, sample_rate=rate)


def _error_result(
    language: str,
    backend: str,
    model: str,
    error: str,
    threads: int = MAX_INFERENCE_THREADS,
) -> Dict[str, Any]:
    return {
        "text": "",
        "latency_ms": 0.0,
        "language": language,
        "backend": backend,
        "model": model,
        "ram_mb": 0.0,
        "cpu_percent": 0.0,
        "threads": threads,
        "error": error,
    }


class BaseOfflineASRBackend(ABC):
    """Abstract base class for persistent, CPU-only, thread-safe offline ASR engines."""

    backend_id: str = "offline-base"
    language_code: str = ""
    model_subdir: str = ""

    def __init__(
        self,
        model_dir: Optional[str | Path] = None,
        threads: int = MAX_INFERENCE_THREADS,
    ) -> None:
        self.threads = _clamp_threads(threads)
        self.model_dir = Path(model_dir).resolve() if model_dir else get_asr_model_dir(self.model_subdir)
        self._lock = threading.RLock()
        self._ready = False
        self._last_error: Optional[str] = None
        self.init_ms: float = 0.0
        self.last_inference_ms: float = 0.0
        self.total_inferences: int = 0

    @property
    def is_ready(self) -> bool:
        """True if the engine has initialized and loaded model assets cleanly."""
        return self._ready

    @property
    def last_error(self) -> Optional[str]:
        """Most recent initialization or inference error message, if any."""
        return self._last_error

    @abstractmethod
    def verify_assets(self) -> Tuple[bool, str]:
        """Verify all required local model and runtime files exist on disk."""

    @abstractmethod
    def _load_model(self) -> None:
        """Load persistent runtime model into memory."""

    @abstractmethod
    def _infer_samples(
        self,
        samples_16k: np.ndarray,
        keywords: Optional[Sequence[str]] = None,
    ) -> str:
        """Run synchronous inference on normalized 16 kHz mono float32 audio."""

    @abstractmethod
    def _unload_model(self) -> None:
        """Release in-memory recognizer/runtime handles."""

    def initialize(self) -> bool:
        """Verify local assets and load the model persistently once."""
        with self._lock:
            if self._ready:
                return True
            ok, msg = self.verify_assets()
            if not ok:
                self._ready = False
                self._last_error = msg
                logger.error(f"[{self.backend_id}] Asset verification failed: {msg}")
                return False

            t0 = time.perf_counter()
            try:
                self._load_model()
                self.init_ms = (time.perf_counter() - t0) * 1000.0
                self._ready = True
                self._last_error = None
                logger.info(
                    f"[{self.backend_id}] Initialized from '{self.model_dir}' "
                    f"in {self.init_ms:.1f}ms (threads={self.threads})"
                )
                return True
            except Exception as exc:
                self._ready = False
                self._last_error = f"{type(exc).__name__}: {exc}"
                logger.error(f"[{self.backend_id}] Initialization failed: {self._last_error}")
                return False

    def shutdown(self) -> None:
        """Release loaded model resources cleanly."""
        with self._lock:
            try:
                self._unload_model()
            except Exception as exc:
                logger.warning(f"[{self.backend_id}] Error during shutdown: {exc}")
            finally:
                self._ready = False

    def transcribe_samples(
        self,
        samples: Any,
        sample_rate: int = TARGET_SAMPLE_RATE,
        keywords: Optional[Sequence[str]] = None,
    ) -> Dict[str, Any]:
        """Transcribe a float32/int audio buffer using the loaded persistent model."""
        with self._lock:
            if not self._ready and not self.initialize():
                return _error_result(
                    self.language_code,
                    self.backend_id,
                    self.model_dir.name,
                    self._last_error or "Model failed to initialize",
                    self.threads,
                )

            try:
                samples_16k = prepare_audio_samples(samples, sample_rate=sample_rate)
            except Exception as exc:
                msg = f"Invalid audio input: {exc}"
                self._last_error = msg
                return _error_result(self.language_code, self.backend_id, self.model_dir.name, msg, self.threads)

            proc = psutil.Process()
            c0 = proc.cpu_times()
            t0 = time.perf_counter()
            try:
                text = self._infer_samples(samples_16k, keywords=keywords).strip()
            except Exception as exc:
                msg = f"Inference failed ({type(exc).__name__}): {exc}"
                self._last_error = msg
                logger.error(f"[{self.backend_id}] {msg}")
                return _error_result(self.language_code, self.backend_id, self.model_dir.name, msg, self.threads)

            dt = max(1e-6, time.perf_counter() - t0)
            c1 = proc.cpu_times()
            n_logical = psutil.cpu_count(logical=True) or 4
            cpu_pct = 100.0 * ((c1.user - c0.user) + (c1.system - c0.system)) / (dt * n_logical)
            mem = proc.memory_info()
            ram_mb = getattr(mem, "peak_wset", mem.rss) / (1024.0 * 1024.0)

            self.last_inference_ms = dt * 1000.0
            self.total_inferences += 1
            self._last_error = None
            return {
                "text": text,
                "latency_ms": self.last_inference_ms,
                "language": self.language_code,
                "backend": self.backend_id,
                "model": self.model_dir.name,
                "ram_mb": ram_mb,
                "cpu_percent": cpu_pct,
                "threads": self.threads,
                "error": None,
            }

    def transcribe_wav_bytes(
        self,
        wav_bytes: bytes,
        keywords: Optional[Sequence[str]] = None,
    ) -> Dict[str, Any]:
        """Transcribe WAV bytes in memory without temporary disk files."""
        try:
            samples_16k = decode_wav_bytes(wav_bytes)
        except Exception as exc:
            msg = f"Malformed WAV input: {exc}"
            self._last_error = msg
            return _error_result(self.language_code, self.backend_id, self.model_dir.name, msg, self.threads)
        return self.transcribe_samples(samples_16k, sample_rate=TARGET_SAMPLE_RATE, keywords=keywords)

    def transcribe_file(
        self,
        wav_filepath: str | Path,
        keywords: Optional[Sequence[str]] = None,
    ) -> Dict[str, Any]:
        """Read a local WAV file from disk and transcribe offline."""
        path = Path(wav_filepath)
        if not path.is_file():
            msg = f"WAV file not found: {path}"
            self._last_error = msg
            return _error_result(self.language_code, self.backend_id, self.model_dir.name, msg, self.threads)
        try:
            data = path.read_bytes()
        except Exception as exc:
            msg = f"Failed reading WAV file {path}: {exc}"
            self._last_error = msg
            return _error_result(self.language_code, self.backend_id, self.model_dir.name, msg, self.threads)
        return self.transcribe_wav_bytes(data, keywords=keywords)


class MoonshineBackend(BaseOfflineASRBackend):
    """Offline English ASR using Moonshine v2 Base Quantized via sherpa-onnx."""

    backend_id = "moonshine-v2-en"
    language_code = "en"
    model_subdir = "moonshine_base_en"

    def __init__(self, model_dir: Optional[str | Path] = None, threads: int = MAX_INFERENCE_THREADS) -> None:
        super().__init__(model_dir=model_dir, threads=threads)
        self._recognizer: Any = None

    def verify_assets(self) -> Tuple[bool, str]:
        required = ("encoder_model.ort", "decoder_model_merged.ort", "tokens.txt")
        missing = [name for name in required if not (self.model_dir / name).is_file()]
        if missing:
            return False, f"Missing Moonshine assets in '{self.model_dir}': {', '.join(missing)}"
        return True, "READY"

    def _load_model(self) -> None:
        import sherpa_onnx

        self._recognizer = sherpa_onnx.OfflineRecognizer.from_moonshine_v2(
            encoder=str(self.model_dir / "encoder_model.ort"),
            decoder=str(self.model_dir / "decoder_model_merged.ort"),
            tokens=str(self.model_dir / "tokens.txt"),
            num_threads=self.threads,
            decoding_method="greedy_search",
            provider="cpu",
        )

    def _infer_samples(
        self,
        samples_16k: np.ndarray,
        keywords: Optional[Sequence[str]] = None,
    ) -> str:
        stream = self._recognizer.create_stream()
        stream.accept_waveform(TARGET_SAMPLE_RATE, samples_16k)
        self._recognizer.decode_stream(stream)
        return str(stream.result.text or "")

    def _unload_model(self) -> None:
        self._recognizer = None


class IndicConformerBackend(BaseOfflineASRBackend):
    """Offline Hindi Devanagari ASR using AI4Bharat IndicConformer CTC INT8 via sherpa-onnx."""

    backend_id = "indicconformer-hi-int8"
    language_code = "hi"
    model_subdir = "indicconformer_hi_int8"

    def __init__(self, model_dir: Optional[str | Path] = None, threads: int = MAX_INFERENCE_THREADS) -> None:
        super().__init__(model_dir=model_dir, threads=threads)
        self._recognizer: Any = None

    def verify_assets(self) -> Tuple[bool, str]:
        required = ("model.int8.onnx", "tokens.txt")
        missing = [name for name in required if not (self.model_dir / name).is_file()]
        if missing:
            return False, f"Missing IndicConformer assets in '{self.model_dir}': {', '.join(missing)}"
        return True, "READY"

    def _load_model(self) -> None:
        import sherpa_onnx

        self._recognizer = sherpa_onnx.OfflineRecognizer.from_nemo_ctc(
            model=str(self.model_dir / "model.int8.onnx"),
            tokens=str(self.model_dir / "tokens.txt"),
            num_threads=self.threads,
            sample_rate=TARGET_SAMPLE_RATE,
            decoding_method="greedy_search",
            provider="cpu",
        )

    def _infer_samples(
        self,
        samples_16k: np.ndarray,
        keywords: Optional[Sequence[str]] = None,
    ) -> str:
        stream = self._recognizer.create_stream()
        stream.accept_waveform(TARGET_SAMPLE_RATE, samples_16k)
        self._recognizer.decode_stream(stream)
        return str(stream.result.text or "")

    def _unload_model(self) -> None:
        self._recognizer = None


class ShrutiBackend(BaseOfflineASRBackend):
    """Offline Hinglish ASR using Shruti Cactus Whistle (.cact) and bundled libcactus.dll."""

    backend_id = "shruti-cactus"
    language_code = "hinglish"
    model_subdir = "shruti_cact"

    def __init__(self, model_dir: Optional[str | Path] = None, threads: int = MAX_INFERENCE_THREADS) -> None:
        super().__init__(model_dir=model_dir, threads=threads)
        self._model: Any = None
        self._weights_path = self.model_dir / "shruti.cact"
        self._lib_path = self.model_dir / "libcactus.dll"

    def verify_assets(self) -> Tuple[bool, str]:
        self._weights_path = self.model_dir / "shruti.cact"
        self._lib_path = self.model_dir / "libcactus.dll"
        missing = []
        if not self._weights_path.is_file():
            missing.append("shruti.cact")
        if not self._lib_path.is_file():
            missing.append("libcactus.dll")
        if missing:
            return False, f"Missing Shruti Cactus assets in '{self.model_dir}': {', '.join(missing)}"
        return True, "READY"

    def _load_model(self) -> None:
        # Enforce strict offline, zero-telemetry, local-DLL loading (never touch HF cache)
        os.environ["CACTUS_TELEMETRY"] = "0"
        os.environ["HF_HUB_OFFLINE"] = "1"
        os.environ["CACTUS_LIB_PATH"] = str(self._lib_path)

        from cactus import Whistle
        from cactus.agent.runtime import set_threads

        with _CACTUS_GLOBAL_LOCK:
            set_threads(self.threads)
            self._model = Whistle(str(self._weights_path))

    def _infer_samples(
        self,
        samples_16k: np.ndarray,
        keywords: Optional[Sequence[str]] = None,
    ) -> str:
        from cactus.agent.runtime import set_threads

        kw_list = [str(k).strip() for k in keywords if str(k).strip()] if keywords else None
        with _CACTUS_GLOBAL_LOCK:
            set_threads(self.threads)
            # Language=None enables Shruti's built-in bilingual HI/EN code-switched decoding
            out = self._model.transcribe(samples_16k, language=None, keywords=kw_list)
        return str((out or {}).get("text") or "")

    def _unload_model(self) -> None:
        if self._model is None:
            return
        with _CACTUS_GLOBAL_LOCK:
            try:
                import cactus.agent.runtime as cactus_rt
                import cactus.agent.whistle as cactus_whistle

                if 3 in getattr(cactus_rt, "_lib_handles", {}):
                    cactus_rt._lib_handles[3].cactus_reset()
                if getattr(cactus_whistle, "_loaded", None) == str(self._weights_path):
                    cactus_whistle._loaded = None
            except Exception as exc:
                logger.debug(f"[{self.backend_id}] Non-fatal reset notice: {exc}")
            finally:
                self._model = None


class OfflineASRManager:
    """Explicit-language coordinator managing Moonshine (en), IndicConformer (hi), and Shruti (hinglish).

    Guarantees:
    - Explicit language selection ('en', 'hi', 'hinglish'); no silent fallback across languages.
    - Pure CPU inference capped at <= 2 threads.
    - Persistent backend reuse and thread-safe execution.
    - Zero cloud API calls or network downloads.
    """

    def __init__(
        self,
        language: str = "en",
        threads: int = MAX_INFERENCE_THREADS,
        eager_init: bool = False,
        model_dirs: Optional[Dict[str, str | Path]] = None,
        backends: Optional[Dict[str, BaseOfflineASRBackend]] = None,
    ) -> None:
        norm_lang = str(language).strip().lower()
        if norm_lang not in SUPPORTED_LANGUAGES:
            raise ValueError(
                f"Unsupported initial language '{language}'. Supported: {', '.join(SUPPORTED_LANGUAGES)}"
            )
        self._language = norm_lang
        self.threads = _clamp_threads(threads)
        self._lock = threading.RLock()

        dirs = model_dirs or {}
        if backends is not None:
            self._backends: Dict[str, BaseOfflineASRBackend] = dict(backends)
        else:
            self._backends = {
                "en": MoonshineBackend(model_dir=dirs.get("en"), threads=self.threads),
                "hi": IndicConformerBackend(model_dir=dirs.get("hi"), threads=self.threads),
                "hinglish": ShrutiBackend(model_dir=dirs.get("hinglish"), threads=self.threads),
            }

        if eager_init:
            self.initialize_language(self._language)

    @property
    def language(self) -> str:
        """Currently selected explicit language ('en', 'hi', or 'hinglish')."""
        return self._language

    def set_language(self, language: str) -> None:
        """Update selected language explicitly; rejects unknown codes while preserving state."""
        norm = str(language or "").strip().lower()
        if norm not in SUPPORTED_LANGUAGES:
            raise ValueError(
                f"Unsupported language '{language}'. Supported: {', '.join(SUPPORTED_LANGUAGES)}"
            )
        with self._lock:
            self._language = norm

    def get_backend(self, language: Optional[str] = None) -> BaseOfflineASRBackend:
        """Return the backend instance registered for the explicit language."""
        lang = self._resolve_language(language)
        backend = self._backends.get(lang)
        if backend is None:
            raise OfflineASRBackendError(f"No backend registered for language '{lang}'")
        return backend

    def initialize_language(self, language: Optional[str] = None) -> Tuple[bool, Optional[str]]:
        """Initialize the backend for a specific language and return (ok, error_msg)."""
        lang = self._resolve_language(language)
        backend = self.get_backend(lang)
        ok = backend.initialize()
        return ok, backend.last_error

    def get_status(self) -> Dict[str, Dict[str, Any]]:
        """Return readiness and error state for every configured language backend."""
        with self._lock:
            return {
                lang: {
                    "backend": bk.backend_id,
                    "ready": bk.is_ready,
                    "error": bk.last_error,
                    "model_dir": str(bk.model_dir),
                    "threads": bk.threads,
                    "total_inferences": bk.total_inferences,
                }
                for lang, bk in self._backends.items()
            }

    def transcribe_samples(
        self,
        samples: Any,
        sample_rate: int = TARGET_SAMPLE_RATE,
        language: Optional[str] = None,
        keywords: Optional[Sequence[str]] = None,
    ) -> Dict[str, Any]:
        """Transcribe audio samples strictly using the selected language backend (no cross-language fallback)."""
        try:
            lang = self._resolve_language(language)
        except ValueError as exc:
            return _error_result(str(language or ""), "none", "", str(exc), self.threads)

        backend = self._backends.get(lang)
        if backend is None:
            return _error_result(lang, "none", "", f"No backend configured for '{lang}'", self.threads)
        return backend.transcribe_samples(samples, sample_rate=sample_rate, keywords=keywords)

    def transcribe_wav_bytes(
        self,
        wav_bytes: bytes,
        language: Optional[str] = None,
        keywords: Optional[Sequence[str]] = None,
    ) -> Dict[str, Any]:
        """Transcribe WAV bytes strictly using the selected language backend."""
        try:
            lang = self._resolve_language(language)
        except ValueError as exc:
            return _error_result(str(language or ""), "none", "", str(exc), self.threads)

        backend = self._backends.get(lang)
        if backend is None:
            return _error_result(lang, "none", "", f"No backend configured for '{lang}'", self.threads)
        return backend.transcribe_wav_bytes(wav_bytes, keywords=keywords)

    def transcribe_file(
        self,
        wav_filepath: str | Path,
        language: Optional[str] = None,
        keywords: Optional[Sequence[str]] = None,
    ) -> Dict[str, Any]:
        """Transcribe a WAV file on disk strictly using the selected language backend."""
        try:
            lang = self._resolve_language(language)
        except ValueError as exc:
            return _error_result(str(language or ""), "none", "", str(exc), self.threads)

        backend = self._backends.get(lang)
        if backend is None:
            return _error_result(lang, "none", "", f"No backend configured for '{lang}'", self.threads)
        return backend.transcribe_file(wav_filepath, keywords=keywords)

    def shutdown(self) -> None:
        """Cleanly unload all initialized backends."""
        with self._lock:
            for bk in self._backends.values():
                bk.shutdown()

    def _resolve_language(self, language: Optional[str]) -> str:
        if language is None:
            return self._language
        norm = str(language).strip().lower()
        if norm not in SUPPORTED_LANGUAGES:
            raise ValueError(
                f"Unsupported language '{language}'. Supported: {', '.join(SUPPORTED_LANGUAGES)}"
            )
        return norm
