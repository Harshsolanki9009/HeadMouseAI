"""Isolated Proof-of-Concept benchmark for Candidate A: Shruti Hindi (Cactus .cact & ONNX)."""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

os.environ["CACTUS_TELEMETRY"] = "0"
os.environ["HF_HUB_OFFLINE"] = "1"

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from metrics import compute_wer_cer, load_audio_16k
from offline_guard import OfflineGuard, folder_size_mb, measure_call, wav_duration_sec


def run_cact(manifest: list[dict], force_lang: str | None, threads: int = 2) -> dict:
    from cactus import Whistle
    from cactus.agent.runtime import set_threads

    weights = ROOT / "models" / "shruti_cact" / "shruti.cact"
    guard = OfflineGuard()
    # Note: first load after download_models() should have libcactus.dll cached locally;
    # enable OfflineGuard BEFORE loading weights to prove zero network access at load + inference!
    guard.enable()
    try:
        def load_fn():
            set_threads(threads)
            return Whistle(str(weights))

        model, cold_ms, cold_cpu, cold_peak = measure_call(load_fn)
        res = _bench_loop(
            name=f"shruti_cact_t{threads}_{force_lang or 'auto'}",
            model_size_mb=folder_size_mb(weights),
            cold_ms=cold_ms,
            cold_peak_mb=cold_peak,
            manifest=manifest,
            fn=lambda wav, samples: model.transcribe(samples, language=force_lang)["text"],
            stream_fn=lambda samples: _run_cact_stream(model, samples, force_lang),
            guard=guard,
        )
        return res
    finally:
        guard.disable()


def _run_cact_stream(model, samples, force_lang: str | None) -> tuple[str, float]:
    chunk_len = 16000  # ~1s chunks per cactus Whistle.stream docs
    chunks = [samples[i : i + chunk_len] for i in range(0, len(samples), chunk_len)]
    committed = []
    final_tail_ms = 0.0
    t_last_start = time.perf_counter()
    for i, ev in enumerate(model.stream(chunks, language=force_lang)):
        if ev.get("text"):
            committed.append(ev["text"].strip())
        if i == len(chunks):  # stop() tail event
            final_tail_ms = (time.perf_counter() - t_last_start) * 1000.0
        elif i == len(chunks) - 1:
            t_last_start = time.perf_counter()
    return " ".join(p for p in committed if p).strip(), final_tail_ms


def run_onnx(manifest: list[dict], variant: str, force_lang: str | None) -> dict:
    from shruti_onnx import Shruti

    folder = ROOT / "models" / ("shruti_onnx" if variant == "4bit" else "shruti_onnx-int8")
    guard = OfflineGuard()
    guard.enable()
    try:
        asr, cold_ms, cold_cpu, cold_peak = measure_call(lambda: Shruti(str(folder), threads=2))
        return _bench_loop(
            name=f"shruti_{variant}_{force_lang or 'auto'}",
            model_size_mb=folder_size_mb(folder),
            cold_ms=cold_ms,
            cold_peak_mb=cold_peak,
            manifest=manifest,
            fn=lambda wav, samples: asr.transcribe(samples, language=force_lang, loops="cut")["text"],
            stream_fn=None,
            guard=guard,
        )
    finally:
        guard.disable()


def _bench_loop(name, model_size_mb, cold_ms, cold_peak_mb, manifest, fn, stream_fn, guard: OfflineGuard) -> dict:
    rows = []
    # Warmup once on shortest clip
    w0 = manifest[0]["wav_16k"]
    s0, _ = load_audio_16k(w0)
    fn(w0, s0)

    for item in manifest:
        wav = item["wav_16k"]
        samples, _ = load_audio_16k(wav)
        dur = wav_duration_sec(wav)
        txt1, ms1, cpu1, peak1 = measure_call(lambda: fn(wav, samples))
        txt2, ms2, cpu2, peak2 = measure_call(lambda: fn(wav, samples))
        wer, cer = compute_wer_cer(item["ref"], txt1)
        row = {
            "id": item["id"],
            "category": item["category"],
            "dur_s": round(dur, 2),
            "ref": item["ref"],
            "hyp1": txt1,
            "hyp2": txt2,
            "stable": (txt1 == txt2),
            "warm_ms_1": round(ms1, 1),
            "warm_ms_2": round(ms2, 1),
            "rtf": round((ms1 / 1000.0) / dur, 3),
            "cpu_sys_pct": round(cpu1, 1),
            "peak_ram_mb": round(max(peak1, peak2), 1),
            "wer": round(wer, 4),
            "cer": round(cer, 4),
        }
        if stream_fn is not None and item["id"] in ("repo_english", "human_hi_loanword", "sapi_en_dictation_long"):
            stxt, tail_ms = stream_fn(samples)
            row["stream_text"] = stxt
            row["speech_end_to_final_ms"] = round(tail_ms, 1)
        rows.append(row)

    return {
        "candidate": name,
        "model_size_mb": round(model_size_mb, 2),
        "cold_load_ms": round(cold_ms, 1),
        "cold_peak_mb": round(cold_peak_mb, 1),
        "overall_peak_mb": round(max(r["peak_ram_mb"] for r in rows), 1),
        "outbound_network_attempts": list(guard.blocked_attempts),
        "clips": rows,
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=("cact", "onnx-4bit", "onnx-int8"), required=True)
    ap.add_argument("--lang", default="auto", choices=("auto", "en", "hi"))
    ap.add_argument("--threads", type=int, default=2)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    manifest = json.loads((ROOT / "test_audio" / "manifest.json").read_text(encoding="utf-8"))
    force_lang = None if args.lang == "auto" else args.lang
    if args.mode == "cact":
        res = run_cact(manifest, force_lang, threads=args.threads)
    elif args.mode == "onnx-4bit":
        res = run_onnx(manifest, "4bit", force_lang)
    else:
        res = run_onnx(manifest, "int8", force_lang)
    Path(args.out).write_text(json.dumps(res, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[DONE] {res['candidate']} | cold={res['cold_load_ms']}ms | peak={res['overall_peak_mb']}MB | blocked_net={len(res['outbound_network_attempts'])}")


if __name__ == "__main__":
    main()
