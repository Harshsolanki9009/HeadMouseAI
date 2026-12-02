"""Isolated Proof-of-Concept benchmark for Candidate B: AI4Bharat IndicConformer Hindi CTC INT8 (sherpa-onnx)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from metrics import compute_wer_cer, load_audio_16k
from offline_guard import OfflineGuard, folder_size_mb, measure_call, wav_duration_sec


def main() -> None:
    import sherpa_onnx

    out_path = Path(sys.argv[1])
    manifest = json.loads((ROOT / "test_audio" / "manifest.json").read_text(encoding="utf-8"))
    model_dir = ROOT / "models" / "indicconformer_hi_int8"
    model_file = model_dir / "model.int8.onnx"
    tokens_file = model_dir / "tokens.txt"

    guard = OfflineGuard()
    guard.enable()
    try:
        def load_rec():
            return sherpa_onnx.OfflineRecognizer.from_nemo_ctc(
                model=str(model_file),
                tokens=str(tokens_file),
                num_threads=2,
                provider="cpu",
            )

        rec, cold_ms, _, cold_peak = measure_call(load_rec)

        def transcribe(samples):
            st = rec.create_stream()
            st.accept_waveform(16000, samples)
            rec.decode_stream(st)
            return st.result.text.strip()

        # Warmup
        s0, _ = load_audio_16k(manifest[0]["wav_16k"])
        transcribe(s0)

        rows = []
        for item in manifest:
            wav = item["wav_16k"]
            samples, _ = load_audio_16k(wav)
            dur = wav_duration_sec(wav)
            txt1, ms1, cpu1, peak1 = measure_call(lambda: transcribe(samples))
            txt2, ms2, cpu2, peak2 = measure_call(lambda: transcribe(samples))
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
                "rtf": round((ms1 / 1000.0) / dur, 3),
                "cpu_sys_pct": round(cpu1, 1),
                "peak_ram_mb": round(max(peak1, peak2), 1),
                "wer": round(wer, 4),
                "cer": round(cer, 4),
            })

        res = {
            "candidate": "indicconformer_hi_ctc_int8",
            "model_size_mb": round(folder_size_mb(model_dir), 2),
            "cold_load_ms": round(cold_ms, 1),
            "cold_peak_mb": round(cold_peak, 1),
            "overall_peak_mb": round(max(r["peak_ram_mb"] for r in rows), 1),
            "outbound_network_attempts": list(guard.blocked_attempts),
            "clips": rows,
        }
        out_path.write_text(json.dumps(res, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"[DONE] {res['candidate']} | cold={res['cold_load_ms']}ms | peak={res['overall_peak_mb']}MB | blocked_net={len(res['outbound_network_attempts'])}")
    finally:
        guard.disable()


if __name__ == "__main__":
    main()
