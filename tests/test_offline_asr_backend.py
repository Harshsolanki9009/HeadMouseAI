"""Isolated unit and integration tests for HeadMouseAI Milestone 1 offline ASR backends."""

from __future__ import annotations

import io
import os
import socket
import sys
import wave
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import numpy as np
import pytest

from utils.resource import get_asr_model_dir
from voice_engine.asr_backend import (
    MAX_INFERENCE_THREADS,
    SUPPORTED_LANGUAGES,
    IndicConformerBackend,
    MoonshineBackend,
    OfflineASRManager,
    ShrutiBackend,
    decode_wav_bytes,
    prepare_audio_samples,
)


def _make_sine_wav_bytes(duration_s: float = 0.6, freq: float = 300.0, rate: int = 16000) -> bytes:
    t = np.linspace(0.0, duration_s, int(rate * duration_s), endpoint=False)
    pcm = (np.sin(2.0 * np.pi * freq * t) * 16000.0).astype(np.int16)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(rate)
        wf.writeframes(pcm.tobytes())
    return buf.getvalue()


def _repo_wav_or_sine(name: str) -> bytes:
    p = Path(__file__).resolve().parent.parent / "scratch" / "test_audio" / name
    if p.is_file():
        return p.read_bytes()
    return _make_sine_wav_bytes(1.0)


@pytest.fixture
def block_network(monkeypatch: pytest.MonkeyPatch):
    """Fail immediately if any code attempts an outbound socket connection."""
    attempts: list[str] = []

    class BlockedSocket(socket.socket):
        def connect(self, address):  # type: ignore[override]
            attempts.append(f"connect:{address}")
            raise OSError(f"Network disabled in offline test: {address}")

        def connect_ex(self, address):  # type: ignore[override]
            attempts.append(f"connect_ex:{address}")
            raise OSError(f"Network disabled in offline test: {address}")

    def blocked_create_conn(address, *args, **kwargs):
        attempts.append(f"create_connection:{address}")
        raise OSError(f"Network disabled in offline test: {address}")

    monkeypatch.setattr(socket, "socket", BlockedSocket)
    monkeypatch.setattr(socket, "create_connection", blocked_create_conn)
    return attempts


# ==============================================================================
# 1-2. Model Paths, Asset Verification & Real Initialization
# ==============================================================================


def test_backend_model_paths_resolve_under_assets_models_asr():
    moon = MoonshineBackend()
    indic = IndicConformerBackend()
    shruti = ShrutiBackend()

    assert moon.model_dir == get_asr_model_dir("moonshine_base_en")
    assert indic.model_dir == get_asr_model_dir("indicconformer_hi_int8")
    assert shruti.model_dir == get_asr_model_dir("shruti_cact")

    assert moon.verify_assets() == (True, "READY")
    assert indic.verify_assets() == (True, "READY")
    assert shruti.verify_assets() == (True, "READY")
    assert (shruti.model_dir / "libcactus.dll").is_file()


def test_all_backends_initialize_transcribe_reuse_and_shutdown_offline(block_network):
    mgr = OfflineASRManager(language="en", threads=2, eager_init=False)
    try:
        # 1. English -> Moonshine v2 Base EN
        ok_en, err_en = mgr.initialize_language("en")
        assert ok_en is True and err_en is None
        b_en = mgr.get_backend("en")
        assert b_en.is_ready is True
        rec_id_en = id(b_en._recognizer)

        en_wav = _repo_wav_or_sine("english_sample.wav")
        r1 = mgr.transcribe_wav_bytes(en_wav, language="en")
        r2 = mgr.transcribe_wav_bytes(en_wav, language="en")
        assert r1["error"] is None and r2["error"] is None
        assert r1["backend"] == "moonshine-v2-en"
        assert r1["language"] == "en"
        assert r1["text"] == r2["text"]
        assert "hello world" in r1["text"].lower() or len(r1["text"]) > 0
        assert id(b_en._recognizer) == rec_id_en
        assert b_en.total_inferences == 2

        # 2. Hindi -> IndicConformer HI INT8
        ok_hi, err_hi = mgr.initialize_language("hi")
        assert ok_hi is True and err_hi is None
        b_hi = mgr.get_backend("hi")
        assert b_hi.is_ready is True
        rec_id_hi = id(b_hi._recognizer)

        hi_wav = _repo_wav_or_sine("hindi_sample.wav")
        h1 = mgr.transcribe_wav_bytes(hi_wav, language="hi")
        h2 = mgr.transcribe_wav_bytes(hi_wav, language="hi")
        assert h1["error"] is None and h2["error"] is None
        assert h1["backend"] == "indicconformer-hi-int8"
        assert h1["language"] == "hi"
        assert h1["text"] == h2["text"]
        assert len(h1["text"]) > 0
        assert id(b_hi._recognizer) == rec_id_hi
        assert b_hi.total_inferences == 2

        # 3. Hinglish -> Shruti Cactus (verify CACTUS_LIB_PATH avoids HF cache)
        ok_hgl, err_hgl = mgr.initialize_language("hinglish")
        assert ok_hgl is True and err_hgl is None
        assert Path(os.environ.get("CACTUS_LIB_PATH", "")) == get_asr_model_dir("shruti_cact") / "libcactus.dll"
        assert os.environ.get("CACTUS_TELEMETRY") == "0"
        assert os.environ.get("HF_HUB_OFFLINE") == "1"

        b_hgl = mgr.get_backend("hinglish")
        assert b_hgl.is_ready is True
        mod_id_hgl = id(b_hgl._model)

        hgl_wav = _repo_wav_or_sine("hinglish_sample.wav")
        s1 = mgr.transcribe_wav_bytes(hgl_wav, language="hinglish")
        s2 = mgr.transcribe_wav_bytes(hgl_wav, language="hinglish")
        assert s1["error"] is None and s2["error"] is None
        assert s1["backend"] == "shruti-cactus"
        assert s1["language"] == "hinglish"
        assert s1["text"] == s2["text"]
        assert len(s1["text"]) > 0
        assert id(b_hgl._model) == mod_id_hgl
        assert b_hgl.total_inferences == 2

        # Zero network attempts across entire init + inference lifecycle
        assert block_network == []
    finally:
        # 9. Shutdown releases resources cleanly
        mgr.shutdown()
        assert mgr.get_backend("en").is_ready is False
        assert mgr.get_backend("en")._recognizer is None
        assert mgr.get_backend("hi").is_ready is False
        assert mgr.get_backend("hi")._recognizer is None
        assert mgr.get_backend("hinglish").is_ready is False
        assert mgr.get_backend("hinglish")._model is None


# ==============================================================================
# 3-4. Explicit Language Routing & Invalid Language Rejection
# ==============================================================================


def test_explicit_language_routing_and_invalid_language_preservation():
    mocks = {}
    for lang, bid in (("en", "moonshine-v2-en"), ("hi", "indicconformer-hi-int8"), ("hinglish", "shruti-cactus")):
        m = MagicMock()
        m.backend_id = bid
        m.is_ready = True
        m.last_error = None
        m.model_dir = Path(f"/mock/{lang}")
        m.threads = 2
        m.total_inferences = 0
        m.transcribe_samples.return_value = {"text": f"ok-{lang}", "backend": bid, "language": lang, "error": None}
        mocks[lang] = m

    mgr = OfflineASRManager(language="en", threads=2, backends=mocks)
    assert SUPPORTED_LANGUAGES == ("en", "hi", "hinglish")

    samples = np.zeros(1600, dtype=np.float32)
    assert mgr.transcribe_samples(samples)["backend"] == "moonshine-v2-en"

    mgr.set_language("hi")
    assert mgr.transcribe_samples(samples)["backend"] == "indicconformer-hi-int8"

    mgr.set_language("hinglish")
    assert mgr.transcribe_samples(samples)["backend"] == "shruti-cactus"

    # Invalid language in constructor
    with pytest.raises(ValueError):
        OfflineASRManager(language="auto")

    # Invalid language in set_language preserves previous selection
    with pytest.raises(ValueError):
        mgr.set_language("fr")
    assert mgr.language == "hinglish"

    # Invalid language in transcribe returns clear error & preserves active language
    err_res = mgr.transcribe_samples(samples, language="auto")
    assert err_res["text"] == ""
    assert err_res["backend"] == "none"
    assert "Unsupported language" in err_res["error"]
    assert mgr.language == "hinglish"


# ==============================================================================
# 5. Empty and Malformed Audio Handling
# ==============================================================================


@pytest.mark.parametrize(
    "bad_wav",
    [
        b"",
        b"RIFF1234",
        b"NOT_A_WAV_HEADER" * 5,
        b"RIFF\x24\x00\x00\x00WAVEfmt \x10\x00\x00\x00\x01\x00\x01\x00\x80>\x00\x00\x00}\x00\x00\x02\x00\x10\x00data\x00\x00\x00\x00",
    ],
)
def test_malformed_and_empty_wav_bytes_handled_cleanly(bad_wav: bytes):
    with pytest.raises(ValueError):
        decode_wav_bytes(bad_wav)

    mgr = OfflineASRManager(language="en", backends={"en": MoonshineBackend()})
    # Short-circuit before needing actual recognizer if malformed WAV fails decode cleanly
    res = mgr.transcribe_wav_bytes(bad_wav, language="en")
    assert res["text"] == ""
    assert res["error"] is not None


def test_empty_and_nonfinite_sample_arrays_rejected():
    for bad in (
        None,
        np.array([], dtype=np.float32),
        np.zeros((2, 2, 2), dtype=np.float32),
        np.array([0.1, np.nan, 0.2], dtype=np.float32),
        np.array([0.1, np.inf], dtype=np.float32),
    ):
        with pytest.raises(ValueError):
            prepare_audio_samples(bad)


def test_transcribe_samples_returns_error_on_empty_buffer(tmp_path: Path):
    fake_dir = tmp_path / "moonshine"
    fake_dir.mkdir()
    for name in ("encoder_model.ort", "decoder_model_merged.ort", "tokens.txt"):
        (fake_dir / name).write_bytes(b"stub")

    backend = MoonshineBackend(model_dir=fake_dir)
    backend._ready = True  # simulate already-loaded model
    backend._recognizer = MagicMock()
    res = backend.transcribe_samples(np.array([], dtype=np.float32))
    assert res["text"] == ""
    assert "Invalid audio input" in res["error"]
    backend._recognizer.create_stream.assert_not_called()


# ==============================================================================
# 6. Initialization Error Reporting & No Silent Cross-Language Fallback
# ==============================================================================


def test_missing_model_assets_fail_cleanly_without_silent_fallback(tmp_path: Path):
    empty_en = tmp_path / "missing_en"
    empty_hi = tmp_path / "missing_hi"
    empty_hgl = tmp_path / "missing_hgl"
    empty_en.mkdir()
    empty_hi.mkdir()
    empty_hgl.mkdir()

    # Keep Shruti working in manager to prove a failing 'en' backend NEVER silently falls back to 'hinglish'
    shruti_ok = ShrutiBackend()
    mgr = OfflineASRManager(
        language="en",
        backends={
            "en": MoonshineBackend(model_dir=empty_en),
            "hi": IndicConformerBackend(model_dir=empty_hi),
            "hinglish": shruti_ok,
        },
    )
    ok_en, err_en = mgr.initialize_language("en")
    assert ok_en is False
    assert err_en is not None and "Missing Moonshine assets" in err_en

    ok_hi, err_hi = mgr.initialize_language("hi")
    assert ok_hi is False
    assert err_hi is not None and "Missing IndicConformer assets" in err_hi

    b_hgl_bad = ShrutiBackend(model_dir=empty_hgl)
    assert b_hgl_bad.initialize() is False
    assert b_hgl_bad.last_error is not None and "Missing Shruti Cactus assets" in b_hgl_bad.last_error

    # Attempt inference in 'en' -> must fail on 'en' cleanly, NEVER execute shruti_ok
    res = mgr.transcribe_samples(np.zeros(1600, dtype=np.float32), language="en")
    assert res["text"] == ""
    assert res["language"] == "en"
    assert res["backend"] == "moonshine-v2-en"
    assert "Missing Moonshine assets" in res["error"]
    assert shruti_ok.is_ready is False
    assert mgr.language == "en"


# ==============================================================================
# 8. Thread Cap Enforcement
# ==============================================================================


def test_thread_cap_enforced_across_all_backends(tmp_path: Path):
    mgr = OfflineASRManager(language="en", threads=16)
    assert mgr.threads == MAX_INFERENCE_THREADS == 2
    for lang in SUPPORTED_LANGUAGES:
        assert mgr.get_backend(lang).threads == 2

    # Verify thread cap is forwarded verbatim to sherpa-onnx and cactus runtimes
    moon_dir = tmp_path / "m"
    moon_dir.mkdir()
    for f in ("encoder_model.ort", "decoder_model_merged.ort", "tokens.txt"):
        (moon_dir / f).write_bytes(b"x")

    fake_sherpa = SimpleNamespace(OfflineRecognizer=MagicMock())
    fake_sherpa.OfflineRecognizer.from_moonshine_v2.return_value = MagicMock()
    with patch.dict(sys.modules, {"sherpa_onnx": fake_sherpa}):
        mb = MoonshineBackend(model_dir=moon_dir, threads=99)
        assert mb.initialize() is True
        _, kwargs = fake_sherpa.OfflineRecognizer.from_moonshine_v2.call_args
        assert kwargs["num_threads"] == 2

    ind_dir = tmp_path / "i"
    ind_dir.mkdir()
    for f in ("model.int8.onnx", "tokens.txt"):
        (ind_dir / f).write_bytes(b"x")
    fake_sherpa.OfflineRecognizer.from_nemo_ctc.return_value = MagicMock()
    with patch.dict(sys.modules, {"sherpa_onnx": fake_sherpa}):
        ib = IndicConformerBackend(model_dir=ind_dir, threads=10)
        assert ib.initialize() is True
        _, kwargs = fake_sherpa.OfflineRecognizer.from_nemo_ctc.call_args
        assert kwargs["num_threads"] == 2

    # Verify ShrutiBackend enforces set_threads(2) via cactus.agent.runtime
    shr_dir = tmp_path / "s"
    shr_dir.mkdir()
    (shr_dir / "shruti.cact").write_bytes(b"x")
    (shr_dir / "libcactus.dll").write_bytes(b"x")
    mock_set_threads = MagicMock()
    mock_whistle = MagicMock()
    with patch.dict(
        sys.modules,
        {
            "cactus": SimpleNamespace(Whistle=mock_whistle),
            "cactus.agent": SimpleNamespace(),
            "cactus.agent.runtime": SimpleNamespace(set_threads=mock_set_threads),
        },
    ):
        sb = ShrutiBackend(model_dir=shr_dir, threads=12)
        assert sb.initialize() is True
        mock_set_threads.assert_called_with(2)
        assert mgr.get_status()["en"]["threads"] == 2
