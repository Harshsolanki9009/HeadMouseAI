"""Run every isolated ASR candidate benchmark in its own clean subprocess and summarize results."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PY = str(ROOT / ".venv_poc" / "Scripts" / "python.exe")
OUT_DIR = ROOT / "results"
OUT_DIR.mkdir(parents=True, exist_ok=True)


def run_job(label: str, script: str, extra_args: list[str]) -> dict | None:
    out_file = OUT_DIR / f"{label}.json"
    cmd = [PY, "-u", str(ROOT / script), *extra_args, str(out_file)]
    print(f"\n>>> RUNNING {label}", flush=True)
    p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if p.stdout.strip():
        print(p.stdout.strip(), flush=True)
    if p.returncode != 0 or not out_file.exists():
        print(f"[FAILED] {label} rc={p.returncode}\nSTDERR: {p.stderr[-800:]}", flush=True)
        return None
    return json.loads(out_file.read_text(encoding="utf-8"))


def main() -> None:
    jobs = [
        ("shruti_cact_t2_auto", "poc_shruti.py", ["--mode", "cact", "--lang", "auto", "--threads", "2", "--out"]),
        ("shruti_cact_t2_en", "poc_shruti.py", ["--mode", "cact", "--lang", "en", "--threads", "2", "--out"]),
        ("shruti_cact_t0_auto", "poc_shruti.py", ["--mode", "cact", "--lang", "auto", "--threads", "0", "--out"]),
        ("shruti_onnx_int8_auto", "poc_shruti.py", ["--mode", "onnx-int8", "--lang", "auto", "--out"]),
        ("shruti_onnx_4bit_auto", "poc_shruti.py", ["--mode", "onnx-4bit", "--lang", "auto", "--out"]),
        ("indicconformer_hi_int8", "poc_indicconformer.py", []),
        ("vosk_hi", "poc_vosk.py", ["--variant", "hi", "--out"]),
        ("vosk_en_in", "poc_vosk.py", ["--variant", "en-in", "--out"]),
        ("vosk_en_us", "poc_vosk.py", ["--variant", "en-us", "--out"]),
        ("moonshine_base_en", "poc_additional.py", ["--kind", "moonshine_base_en", "--out"]),
        ("parakeet_110m_en", "poc_additional.py", ["--kind", "parakeet_110m_en", "--out"]),
        ("baseline_whisper_base", "poc_whisper_baseline.py", []),
    ]

    all_res = []
    for label, script, args in jobs:
        r = run_job(label, script, args)
        if r:
            all_res.append(r)

    (OUT_DIR / "all_results.json").write_text(json.dumps(all_res, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nAll done: {len(all_res)}/{len(jobs)} succeeded -> {OUT_DIR / 'all_results.json'}")


if __name__ == "__main__":
    main()
