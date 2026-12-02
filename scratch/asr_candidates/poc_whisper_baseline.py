"""Apples-to-apples local Whisper ggml-base.bin (persistent greedy server) baseline on manifest.json."""

from __future__ import annotations

import json
import socket
import subprocess
import sys
import time
import urllib.request
import uuid
from pathlib import Path

import psutil

ROOT = Path(__file__).resolve().parent
REPO = ROOT.parent.parent
sys.path.insert(0, str(ROOT))

from metrics import compute_wer_cer
from offline_guard import folder_size_mb, wav_duration_sec


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def infer_wav(port: int, wav_bytes: bytes, lang: str, timeout_s: float = 45.0) -> str:
    boundary = f"----HM{uuid.uuid4().hex}"
    body = (
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"response_format\"\r\n\r\njson\r\n"
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"temperature\"\r\n\r\n0.0\r\n"
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"language\"\r\n\r\n{lang}\r\n"
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"a.wav\"\r\nContent-Type: audio/wav\r\n\r\n"
    ).encode() + wav_bytes + f"\r\n--{boundary}--\r\n".encode()
    req = urllib.request.Request(
        f"http://127.0.0.1:{port}/inference",
        data=body,
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout_s) as resp:
        return json.loads(resp.read().decode("utf-8", errors="replace")).get("text", "").strip()


def start_srv(srv: Path, model: Path, port: int):
    return subprocess.Popen(
        [str(srv), "-m", str(model), "--host", "127.0.0.1", "--port", str(port), "-t", "2", "-bs", "1", "-bo", "1", "-mc", "0", "-nt", "--suppress-nst"],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, creationflags=0x08000000,
    )


def wait_srv(port: int, proc) -> float:
    t0 = time.perf_counter()
    while time.perf_counter() - t0 < 20.0:
        if proc.poll() is not None:
            raise RuntimeError("whisper-server exited early")
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=0.5) as r:
                if r.status == 200:
                    return (time.perf_counter() - t0) * 1000.0
        except Exception:
            time.sleep(0.05)
    raise TimeoutError("whisper-server startup timeout")


def main() -> None:
    out_path = Path(sys.argv[1])
    manifest = json.loads((ROOT / "test_audio" / "manifest.json").read_text(encoding="utf-8"))
    srv = REPO / "assets" / "bin" / "whisper" / "whisper-server.exe"
    model = REPO / "assets" / "models" / "whisper" / "ggml-base.bin"
    port = free_port()

    proc = start_srv(srv, model, port)
    try:
        cold_ms = wait_srv(port, proc)
        ps = psutil.Process(proc.pid)
        cold_peak = getattr(ps.memory_info(), "peak_wset", ps.memory_info().rss) / (1024 * 1024)

        # Warmup
        infer_wav(port, Path(manifest[0]["wav_16k"]).read_bytes(), "en")

        rows = []
        n_logical = psutil.cpu_count(logical=True) or 4
        for item in manifest:
            wav = item["wav_16k"]
            wav_bytes = Path(wav).read_bytes()
            dur = wav_duration_sec(wav)
            lang = "hi" if "hi_" in item["id"] or "hindi" in item["id"] else ("auto" if "hinglish" in item["id"] else "en")

            try:
                c0 = ps.cpu_times()
                ts = time.perf_counter()
                txt1 = infer_wav(port, wav_bytes, lang, timeout_s=45.0)
                dt1 = max(1e-6, time.perf_counter() - ts)
                c1 = ps.cpu_times()
                cpu1 = 100.0 * ((c1.user - c0.user) + (c1.system - c0.system)) / (dt1 * n_logical)
                ts2 = time.perf_counter()
                txt2 = infer_wav(port, wav_bytes, lang, timeout_s=45.0)
                dt2 = time.perf_counter() - ts2
                peak = getattr(ps.memory_info(), "peak_wset", ps.memory_info().rss) / (1024 * 1024)
            except Exception as e:
                print(f"  [WHISPER TIMEOUT/ERR] {item['id']}: {e}", flush=True)
                txt1 = f"[TIMEOUT_OR_ERROR: {type(e).__name__}]"
                txt2 = txt1
                dt1 = 45.0
                dt2 = 45.0
                cpu1 = 0.0
                peak = getattr(ps.memory_info(), "peak_wset", ps.memory_info().rss) / (1024 * 1024)
                # Restart hung server so next clip runs cleanly
                proc.kill()
                proc.wait()
                port = free_port()
                proc = start_srv(srv, model, port)
                wait_srv(port, proc)
                ps = psutil.Process(proc.pid)

            wer, cer = compute_wer_cer(item["ref"], txt1)
            print(f"  [WHISPER] {item['id']} ({dur:.2f}s) -> {dt1*1000:.0f}ms WER={wer:.2f} | {txt1!r}", flush=True)
            rows.append({
                "id": item["id"],
                "category": item["category"],
                "dur_s": round(dur, 2),
                "ref": item["ref"],
                "hyp1": txt1,
                "hyp2": txt2,
                "stable": (txt1 == txt2),
                "warm_ms_1": round(dt1 * 1000.0, 1),
                "warm_ms_2": round(dt2 * 1000.0, 1),
                "rtf": round(dt1 / dur, 3),
                "cpu_sys_pct": round(cpu1, 1),
                "peak_ram_mb": round(peak, 1),
                "wer": round(wer, 4),
                "cer": round(cer, 4),
            })

        res = {
            "candidate": "baseline_whisper_base_srv_greedy",
            "model_size_mb": round(folder_size_mb(model), 2),
            "cold_load_ms": round(cold_ms, 1),
            "cold_peak_mb": round(cold_peak, 1),
            "overall_peak_mb": round(max(r["peak_ram_mb"] for r in rows), 1),
            "outbound_network_attempts": [],
            "clips": rows,
        }
        out_path.write_text(json.dumps(res, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"[DONE] {res['candidate']} | cold={res['cold_load_ms']}ms | peak={res['overall_peak_mb']}MB", flush=True)
    finally:
        proc.kill()
        proc.wait()


if __name__ == "__main__":
    main()
