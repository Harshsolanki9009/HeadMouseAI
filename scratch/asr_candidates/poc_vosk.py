"""Isolated Proof-of-Concept benchmark for Candidate C: Vosk small Hindi / Indian-English / US-English."""

from __future__ import annotations

import argparse
import json
import sys
import time
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from metrics import compute_wer_cer
from offline_guard import OfflineGuard, folder_size_mb, measure_call, wav_duration_sec


def transcribe_vosk(model, wav_path: str, simulate_streaming: bool = False) -> tuple[str, float]:
    from vosk import KaldiRecognizer

    with wave.open(wav_path, "rb") as wf:
        rec = KaldiRecognizer(model, wf.getframerate())
        chunks = []
        while True:
            data = wf.readframes(3200)  # 200 ms chunk @ 16kHz
            if not data:
                break
            chunks.append(data)

    for ch in chunks[:-1]:
        rec.AcceptWaveform(ch)
    # Speech-end-to-final-text: last chunk + FinalResult()
    t_end0 = time.perf_counter()
    if chunks:
        rec.AcceptWaveform(chunks[-1])
    res = json.loads(rec.FinalResult())
    end_to_final_ms = (time.perf_counter() - t_end0) * 1000.0
    return (res.get("text") or "").strip(), end_to_final_ms


def main() -> None:
    from vosk import Model, SetLogLevel

    SetLogLevel(-1)
    ap = argparse.ArgumentParser()
    ap.add_argument("--variant", choices=("hi", "en-in", "en-us"), required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    dir_map = {
        "hi": "vosk-model-small-hi-0.22",
        "en-in": "vosk-model-small-en-in-0.4",
        "en-us": "vosk-model-small-en-us-0.15",
    }
    model_dir = ROOT / "models" / dir_map[args.variant]
    manifest = json.loads((ROOT / "test_audio" / "manifest.json").read_text(encoding="utf-8"))

    guard = OfflineGuard()
    guard.enable()
    try:
        model, cold_ms, _, cold_peak = measure_call(lambda: Model(str(model_dir)))

        # Warmup
        transcribe_vosk(model, manifest[0]["wav_16k"])

        rows = []
        for item in manifest:
            wav = item["wav_16k"]
            dur = wav_duration_sec(wav)
            (txt1, end_ms1), ms1, cpu1, peak1 = measure_call(lambda: transcribe_vosk(model, wav))
            (txt2, end_ms2), ms2, cpu2, peak2 = measure_call(lambda: transcribe_vosk(model, wav))
            wer, cer = compute_wer_cer(item["ref"], txt1)
            rows.append({
                "id": item["id"],
                "category": item["category"],
                "dur_s": round(dur, 2),
                "ref": item["ref"],
                "hyp1": txt1,
                "hyp2": txt2,
                "stable": (txt1 == txt2),
                "warm_ms_1": round(ms1, 1),
                "warm_ms_2": round(ms2, 1),
                "speech_end_to_final_ms": round(end_ms1, 1),
                "rtf": round((ms1 / 1000.0) / dur, 3),
                "cpu_sys_pct": round(cpu1, 1),
                "peak_ram_mb": round(max(peak1, peak2), 1),
                "wer": round(wer, 4),
                "cer": round(cer, 4),
            })

        res = {
            "candidate": f"vosk_{args.variant}",
            "model_size_mb": round(folder_size_mb(model_dir), 2),
            "cold_load_ms": round(cold_ms, 1),
            "cold_peak_mb": round(cold_peak, 1),
            "overall_peak_mb": round(max(r["peak_ram_mb"] for r in rows), 1),
            "outbound_network_attempts": list(guard.blocked_attempts),
            "clips": rows,
        }
        Path(args.out).write_text(json.dumps(res, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"[DONE] {res['candidate']} | cold={res['cold_load_ms']}ms | peak={res['overall_peak_mb']}MB | blocked_net={len(res['outbound_network_attempts'])}")
    finally:
        guard.disable()


if __name__ == "__main__":
    main()
