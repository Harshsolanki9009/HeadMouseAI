"""Prepare local 16kHz PCM WAV test suite: existing scratch/test_audio + real human Common Voice 17 clips."""

from __future__ import annotations

import json
import urllib.request
from pathlib import Path

import numpy as np

from metrics import ensure_pcm16_wav, load_audio_16k

ROOT = Path(__file__).resolve().parent
OUT_DIR = ROOT / "test_audio"
OUT_DIR.mkdir(parents=True, exist_ok=True)
REPO_AUDIO = ROOT.parent / "test_audio"


def fetch_cv_clips() -> list[dict]:
    """Fetch real human Hindi, Indian-English, and code-switched clips from Common Voice 17 test split."""
    picked = []

    def get_json(url: str) -> dict:
        req = urllib.request.Request(url, headers={"User-Agent": "HeadMouseAI-POC"})
        with urllib.request.urlopen(req, timeout=20) as r:
            return json.loads(r.read().decode("utf-8"))

    hi_rows = get_json(
        "https://datasets-server.huggingface.co/rows?dataset=fixie-ai/common_voice_17_0&config=hi&split=test&offset=0&length=40"
    ).get("rows", [])
    en_rows0 = get_json(
        "https://datasets-server.huggingface.co/rows?dataset=fixie-ai/common_voice_17_0&config=en&split=test&offset=0&length=50"
    ).get("rows", [])
    en_rows2 = get_json(
        "https://datasets-server.huggingface.co/rows?dataset=fixie-ai/common_voice_17_0&config=en&split=test&offset=200&length=50"
    ).get("rows", [])

    # Pick 2 pure/everyday Hindi human clips (short + medium/loanword)
    hi_targets = []
    for r in hi_rows:
        row = r["row"]
        s = row.get("sentence", "")
        if "होमवर्क" in s and len(hi_targets) == 0:
            hi_targets.append(("human_hi_loanword", "hindi_human", row))
        elif len(s.split()) >= 8 and "होमवर्क" not in s and len(hi_targets) == 1:
            hi_targets.append(("human_hi_long", "hindi_human_long", row))
        if len(hi_targets) >= 2:
            break
    if not any(x[0] == "human_hi_short" for x in hi_targets) and hi_rows:
        hi_targets.insert(0, ("human_hi_short", "hindi_human_short", hi_rows[0]["row"]))

    # Pick 2 Indian-English human clips
    en_targets = []
    for r in en_rows0 + en_rows2:
        row = r["row"]
        acc = str(row.get("accent", "")).lower()
        if "india" in acc or "south asia" in acc:
            cid = f"human_en_in_{len(en_targets) + 1}"
            en_targets.append((cid, "english_in_human", row))
            if len(en_targets) >= 2:
                break

    for cid, cat, row in hi_targets + en_targets:
        src_url = row["audio"][0]["src"]
        raw_path = OUT_DIR / f"{cid}_raw.mp3"
        wav_path = OUT_DIR / f"{cid}_16k.wav"
        if not wav_path.exists():
            req = urllib.request.Request(src_url, headers={"User-Agent": "HeadMouseAI-POC"})
            with urllib.request.urlopen(req, timeout=30) as resp:
                raw_path.write_bytes(resp.read())
            ensure_pcm16_wav(raw_path, wav_path)
            raw_path.unlink(missing_ok=True)
            print(f"[CV] Saved {wav_path.name}: {row['sentence']!r}")
        picked.append({"id": cid, "category": cat, "orig_path": str(wav_path), "wav_16k": str(wav_path), "ref": row["sentence"]})

    # Construct 1 multi-clause human Hinglish spliced clip (~10s): pure human Hindi + human Indian-English
    if hi_targets and en_targets:
        hi_wav = OUT_DIR / f"{hi_targets[0][0]}_16k.wav"
        en_wav = OUT_DIR / f"{en_targets[-1][0]}_16k.wav"
        hi_samples, _ = load_audio_16k(hi_wav)
        en_samples, _ = load_audio_16k(en_wav)
        gap = np.zeros(int(0.25 * 16000), dtype=np.float32)
        combined = np.concatenate([hi_samples, gap, en_samples])
        hinglish_human = OUT_DIR / "human_hinglish_spliced_16k.wav"
        import wave
        pcm = np.clip(combined * 32767.0, -32768, 32767).astype(np.int16)
        with wave.open(str(hinglish_human), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(16000)
            wf.writeframes(pcm.tobytes())
        ref_combined = f"{hi_targets[0][2]['sentence']} {en_targets[-1][2]['sentence']}"
        picked.append({
            "id": "human_hinglish_spliced",
            "category": "hinglish_human_spliced",
            "orig_path": str(hinglish_human),
            "wav_16k": str(hinglish_human),
            "ref": ref_combined,
        })
        print(f"[CV] Created {hinglish_human.name}: {ref_combined!r}")

    return picked


def main() -> None:
    entries = []
    # 1. Exact 3 existing repo samples in scratch/test_audio/
    existing = [
        ("repo_english", "repo_english", REPO_AUDIO / "english_sample.wav", "Hello world, this is a test of hands free voice typing using Whisper."),
        ("repo_hindi_sapi", "repo_hindi_sapi", REPO_AUDIO / "hindi_sample.wav", "Namaste, main HeadMouseAI voice typing ka prayog kar raha hoon."),
        ("repo_hinglish_sapi", "repo_hinglish_sapi", REPO_AUDIO / "hinglish_sample.wav", "Sir mujhe kal college nahi aana because I am not feeling well."),
    ]
    for cid, cat, src, ref in existing:
        out_wav = OUT_DIR / f"{cid}_16k.wav"
        ensure_pcm16_wav(src, out_wav)
        entries.append({"id": cid, "category": cat, "orig_path": str(src), "wav_16k": str(out_wav), "ref": ref})

    # 2. Longer SAPI English continuous dictation clip (~11s)
    import subprocess
    long_en_wav = OUT_DIR / "sapi_en_dictation_long_16k.wav"
    long_en_text = "Good morning everyone, please open the browser, check the weather forecast, and copy the project status notes into a new document before noon."
    if not long_en_wav.exists():
        raw_sapi = OUT_DIR / "sapi_en_long_raw.wav"
        ps = f"""
Add-Type -AssemblyName System.Speech
$s = New-Object System.Speech.Synthesis.SpeechSynthesizer
$fmt = New-Object System.Speech.AudioFormat.SpeechAudioFormatInfo(16000, [System.Speech.AudioFormat.AudioBitsPerSample]::Sixteen, [System.Speech.AudioFormat.AudioChannel]::Mono)
$s.SetOutputToWaveFile('{raw_sapi}', $fmt)
$s.Speak('{long_en_text}')
$s.SetOutputToNull()
$s.Dispose()
"""
        subprocess.run(["powershell", "-NoProfile", "-Command", ps], check=True)
        ensure_pcm16_wav(raw_sapi, long_en_wav)
        raw_sapi.unlink(missing_ok=True)
    entries.append({
        "id": "sapi_en_dictation_long",
        "category": "english_long",
        "orig_path": str(long_en_wav),
        "wav_16k": str(long_en_wav),
        "ref": long_en_text,
    })

    # 3. Genuine human Common Voice clips (Hindi, Indian-English, Hinglish spliced)
    entries.extend(fetch_cv_clips())

    manifest = OUT_DIR / "manifest.json"
    manifest.write_text(json.dumps(entries, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Manifest written: {manifest} ({len(entries)} clips)")


if __name__ == "__main__":
    main()
