"""Final Phase 3/4 probes:
1. Shruti keyword biasing + detected language tags.
2. Combined RAM footprint of IndicConformer HI INT8 + Moonshine v2 Base EN (+ optional Shruti).
3. Pause-split clause routing on human_hinglish_spliced vs Shruti single-model.
"""

from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

import numpy as np
import psutil

os.environ["CACTUS_TELEMETRY"] = "0"
os.environ["HF_HUB_OFFLINE"] = "1"

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from metrics import compute_wer_cer, load_audio_16k
from offline_guard import OfflineGuard, measure_call


def rss_mb() -> float:
    return psutil.Process().memory_info().rss / (1024 * 1024)


def peak_mb() -> float:
    m = psutil.Process().memory_info()
    return getattr(m, "peak_wset", m.rss) / (1024 * 1024)


def main() -> None:
    import sherpa_onnx
    from cactus import Whistle
    from cactus.agent.runtime import set_threads

    manifest = json.loads((ROOT / "test_audio" / "manifest.json").read_text(encoding="utf-8"))
    guard = OfflineGuard()
    guard.enable()
    report = {}
    try:
        # Step 1: Shruti language tags + keyword biasing probe
        set_threads(2)
        cact_path = ROOT / "models" / "shruti_cact" / "shruti.cact"
        shruti = Whistle(str(cact_path))
        report["rss_after_shruti_mb"] = round(rss_mb(), 1)

        kw_tests = []
        kws = ["HeadMouseAI", "Whisper", "homework", "Visual Studio Code", "browser", "Angelo Mathews", "Sri Lanka", "One Day"]
        for cid in ("repo_english", "repo_hindi_sapi", "human_hi_loanword", "human_hi_long"):
            item = next(x for x in manifest if x["id"] == cid)
            samples, _ = load_audio_16k(item["wav_16k"])
            plain = shruti.transcribe(samples, language=None)
            biased = shruti.transcribe(samples, language=None, keywords=kws)
            kw_tests.append({
                "id": cid,
                "plain_lang": plain.get("language"),
                "plain_text": plain.get("text"),
                "biased_lang": biased.get("language"),
                "biased_text": biased.get("text"),
            })
        report["shruti_keyword_probe"] = kw_tests

        # Step 2: Load IndicConformer HI INT8 into SAME process
        t0 = time.perf_counter()
        ind_dir = ROOT / "models" / "indicconformer_hi_int8"
        rec_hi = sherpa_onnx.OfflineRecognizer.from_nemo_ctc(
            model=str(ind_dir / "model.int8.onnx"),
            tokens=str(ind_dir / "tokens.txt"),
            num_threads=2,
            provider="cpu",
        )
        report["indic_load_ms"] = round((time.perf_counter() - t0) * 1000.0, 1)
        report["rss_after_shruti_plus_indic_mb"] = round(rss_mb(), 1)

        # Step 3: Load Moonshine v2 Base EN into SAME process
        t1 = time.perf_counter()
        ms_dir = ROOT / "models" / "sherpa-onnx-moonshine-base-en-quantized-2026-02-27"
        rec_en = sherpa_onnx.OfflineRecognizer.from_moonshine_v2(
            encoder=str(next(ms_dir.rglob("*encoder*.ort"))),
            decoder=str(next(ms_dir.rglob("*decoder*.ort"))),
            tokens=str(ms_dir / "tokens.txt"),
            num_threads=2,
            provider="cpu",
        )
        report["moonshine_load_ms"] = round((time.perf_counter() - t1) * 1000.0, 1)
        report["rss_all_three_mb"] = round(rss_mb(), 1)
        report["peak_all_three_mb"] = round(peak_mb(), 1)

        # Step 4: Clause-split routing test on human_hinglish_spliced using silence energy gap
        item_spl = next(x for x in manifest if x["id"] == "human_hinglish_spliced")
        wav_spl, _ = load_audio_16k(item_spl["wav_16k"])
        # Split on >=180ms contiguous low-energy frames (<0.005 RMS)
        blk = 480  # 30ms
        n_blks = len(wav_spl) // blk
        sil_run = 0
        split_idx = None
        for bi in range(n_blks):
            seg = wav_spl[bi * blk : (bi + 1) * blk]
            rms = float(np.sqrt(np.mean(seg * seg)))
            if rms < 0.005:
                sil_run += 1
                if sil_run >= 6 and bi * blk > 16000:
                    split_idx = (bi - 2) * blk
                    break
            else:
                sil_run = 0

        if split_idx:
            c1, c2 = wav_spl[:split_idx], wav_spl[split_idx:]
            def route_clause(samples_seg):
                det = shruti.transcribe(samples_seg, language=None)
                lang = det.get("language", "en")
                if lang == "hi":
                    st = rec_hi.create_stream()
                    st.accept_waveform(16000, samples_seg)
                    rec_hi.decode_stream(st)
                    return lang, st.result.text.strip()
                else:
                    st = rec_en.create_stream()
                    st.accept_waveform(16000, samples_seg)
                    rec_en.decode_stream(st)
                    return lang, st.result.text.strip()

            t_r0 = time.perf_counter()
            r1 = route_clause(c1)
            r2 = route_clause(c2)
            r_ms = (time.perf_counter() - t_r0) * 1000.0
            merged = f"{r1[1]} {r2[1]}".strip()
            wer, cer = compute_wer_cer(item_spl["ref"], merged)
            report["clause_routed_hinglish"] = {
                "split_sec": round(split_idx / 16000.0, 2),
                "clause1": r1,
                "clause2": r2,
                "merged": merged,
                "latency_ms": round(r_ms, 1),
                "wer": round(wer, 4),
                "cer": round(cer, 4),
            }

        report["outbound_network_attempts"] = list(guard.blocked_attempts)
    finally:
        guard.disable()

    out = ROOT / "results" / "final_probes.json"
    out.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
