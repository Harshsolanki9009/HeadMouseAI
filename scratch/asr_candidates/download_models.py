"""Download and verify isolated ASR candidate models into scratch/asr_candidates/models/."""

from __future__ import annotations

import hashlib
import os
import tarfile
import time
import urllib.request
import zipfile
from pathlib import Path

os.environ["CACTUS_TELEMETRY"] = "0"

ROOT = Path(__file__).resolve().parent
MODELS_DIR = ROOT / "models"
MODELS_DIR.mkdir(parents=True, exist_ok=True)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(1024 * 1024):
            h.update(chunk)
    return h.hexdigest()


def download_url(url: str, dest: Path, expected_sha256: str | None = None) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists() and dest.stat().st_size > 0:
        if expected_sha256:
            actual = sha256_file(dest)
            if actual == expected_sha256:
                print(f"[SKIP+OK] {dest.name} sha256={actual[:16]}...", flush=True)
                return dest
            print(f"[RE-DL] {dest.name} sha256 mismatch", flush=True)
        else:
            print(f"[SKIP] {dest.name} ({dest.stat().st_size / (1024*1024):.2f} MB)", flush=True)
            return dest

    print(f"[DL] {url} -> {dest}", flush=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    tmp.unlink(missing_ok=True)
    req = urllib.request.Request(url, headers={"User-Agent": "HeadMouseAI-POC"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        total = int(resp.headers.get("Content-Length") or 0)
        done = 0
        last_log = time.monotonic()
        with open(tmp, "wb") as out:
            while True:
                chunk = resp.read(256 * 1024)
                if not chunk:
                    break
                out.write(chunk)
                done += len(chunk)
                if time.monotonic() - last_log > 5.0:
                    pct = f" ({100*done/total:.0f}%)" if total else ""
                    print(f"  ... {done/(1024*1024):.1f} MB{pct}", flush=True)
                    last_log = time.monotonic()
    tmp.replace(dest)
    actual = sha256_file(dest)
    if expected_sha256 and actual != expected_sha256:
        raise RuntimeError(f"Checksum mismatch for {dest}: got {actual}, expected {expected_sha256}")
    print(f"  [OK] {dest.name} {dest.stat().st_size/(1024*1024):.2f} MB | sha256={actual[:16]}...", flush=True)
    return dest


def main() -> None:
    # 1. Shruti Hindi (.cact 4-bit for Cactus engine)
    download_url(
        "https://huggingface.co/udgamlabs/Shruti/resolve/main/shruti.cact",
        MODELS_DIR / "shruti_cact" / "shruti.cact",
        expected_sha256="b189e954aaed4a9fd41acbad3ac05e486381e96325b22a4c695b9ea5153d7065",
    )

    # 2. Shruti Hindi ONNX (4-bit and int8)
    for variant in ("onnx", "onnx-int8"):
        for fname in ("frontend.onnx", "encoder.onnx", "decoder.onnx", "shruti.json"):
            download_url(
                f"https://huggingface.co/udgamlabs/Shruti-ONNX/resolve/main/hi/{variant}/{fname}",
                MODELS_DIR / f"shruti_{variant}" / fname,
            )

    # 3. IndicConformer Hindi CTC INT8 (sherpa-onnx)
    download_url(
        "https://huggingface.co/daxpatel235/sherpa-onnx-indicconformer-hi-ctc-int8/resolve/main/model.int8.onnx",
        MODELS_DIR / "indicconformer_hi_int8" / "model.int8.onnx",
        expected_sha256="00da0b531b40ca5e85047d228be4737d3d2b2a7c3b02cb47b43c74a512a7db3e",
    )
    download_url(
        "https://huggingface.co/daxpatel235/sherpa-onnx-indicconformer-hi-ctc-int8/resolve/main/tokens.txt",
        MODELS_DIR / "indicconformer_hi_int8" / "tokens.txt",
        expected_sha256="152e58dc9469feb8f74fb006245616ad7cd91b3f7a5ace72ec53f970db10c981",
    )

    # 4. Vosk Small Models (hi, en-in, en-us)
    for zname in (
        "vosk-model-small-hi-0.22.zip",
        "vosk-model-small-en-in-0.4.zip",
        "vosk-model-small-en-us-0.15.zip",
    ):
        zpath = MODELS_DIR / "archives" / zname
        download_url(f"https://alphacephei.com/vosk/models/{zname}", zpath)
        target_dir = MODELS_DIR / zname.removesuffix(".zip")
        if not target_dir.exists():
            print(f"[EXTRACT] {zname}", flush=True)
            with zipfile.ZipFile(zpath) as zf:
                zf.extractall(MODELS_DIR)

    # 5. Additional Non-Whisper Candidates (sherpa-onnx)
    for tname in (
        "sherpa-onnx-moonshine-base-en-quantized-2026-02-27.tar.bz2",
        "sherpa-onnx-nemo-parakeet_tdt_ctc_110m-en-36000-int8.tar.bz2",
        "sherpa-onnx-omnilingual-asr-1600-languages-300M-ctc-v2-int8.tar.bz2",
    ):
        tpath = MODELS_DIR / "archives" / tname
        download_url(
            f"https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/{tname}",
            tpath,
        )
        target_dir = MODELS_DIR / tname.removesuffix(".tar.bz2")
        if not target_dir.exists():
            print(f"[EXTRACT] {tname}", flush=True)
            with tarfile.open(tpath, "r:bz2") as tf:
                tf.extractall(MODELS_DIR)

    # 6. Pre-warm Cactus native runtime library if supported on Windows
    try:
        from cactus import Whistle
        cact_path = str(MODELS_DIR / "shruti_cact" / "shruti.cact")
        print("[CACTUS] Initializing Whistle to verify/cache native runtime...", flush=True)
        w = Whistle(cact_path)
        print("[CACTUS] Whistle initialized cleanly:", type(w), flush=True)
    except Exception as e:
        print(f"[CACTUS] Init note/error: {type(e).__name__}: {e}", flush=True)


if __name__ == "__main__":
    main()
