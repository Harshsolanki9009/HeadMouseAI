"""Standardized WER, CER, and audio normalization helpers for Phase 3 ASR benchmarks."""

from __future__ import annotations

import re
import unicodedata
import wave
from pathlib import Path
from typing import Tuple

import numpy as np
import soundfile as sf


def load_audio_16k(path: str | Path) -> Tuple[np.ndarray, int]:
    """Load WAV/audio file and return 16 kHz mono float32 array in [-1, 1]."""
    data, sr = sf.read(str(path), dtype="float32", always_2d=False)
    if data.ndim > 1:
        data = np.mean(data, axis=1, dtype=np.float32)
    if sr != 16000:
        n_out = int(round(len(data) * 16000.0 / sr))
        x_old = np.linspace(0.0, 1.0, len(data), endpoint=False)
        x_new = np.linspace(0.0, 1.0, n_out, endpoint=False)
        data = np.interp(x_new, x_old, data).astype(np.float32)
    return data, 16000


def ensure_pcm16_wav(src: str | Path, dest: str | Path) -> Path:
    """Convert any audio file into standard 16 kHz 16-bit mono PCM WAV."""
    samples, sr = load_audio_16k(src)
    pcm = np.clip(samples * 32767.0, -32768, 32767).astype(np.int16)
    dest_p = Path(dest)
    dest_p.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(dest_p), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())
    return dest_p


def normalize_for_eval(text: str) -> str:
    """Unicode NFKC, lowercase Latin, strip punctuation (preserve Devanagari + Latin)."""
    if not text:
        return ""
    s = unicodedata.normalize("NFKC", text.strip().lower())
    s = re.sub(r"[.,!?;:\"'`~()\[\]{}\-_।॥/\\|@#$%^&*+=<>]", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def _levenshtein(seq_a, seq_b) -> int:
    la, lb = len(seq_a), len(seq_b)
    if la == 0:
        return lb
    if lb == 0:
        return la
    prev = list(range(lb + 1))
    for i, a in enumerate(seq_a, start=1):
        curr = [i] + [0] * lb
        for j, b in enumerate(seq_b, start=1):
            cost = 0 if a == b else 1
            curr[j] = min(curr[j - 1] + 1, prev[j] + 1, prev[j - 1] + cost)
        prev = curr
    return prev[lb]


def compute_wer_cer(reference: str, hypothesis: str) -> Tuple[float, float]:
    """Compute Word Error Rate and Character Error Rate (0.0 to >1.0 scale)."""
    ref_norm = normalize_for_eval(reference)
    hyp_norm = normalize_for_eval(hypothesis)

    ref_words = ref_norm.split()
    hyp_words = hyp_norm.split()
    wer = (_levenshtein(ref_words, hyp_words) / len(ref_words)) if ref_words else (0.0 if not hyp_words else 1.0)

    ref_chars = list(ref_norm)
    hyp_chars = list(hyp_norm)
    cer = (_levenshtein(ref_chars, hyp_chars) / len(ref_chars)) if ref_chars else (0.0 if not hyp_chars else 1.0)
    return wer, cer
