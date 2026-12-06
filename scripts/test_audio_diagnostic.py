"""Opt-in real microphone WAV diagnostic & A/B Whisper prompt comparison tool."""

from __future__ import annotations

import argparse
import sys
import tempfile
from pathlib import Path

_SRC_DIR = Path(__file__).resolve().parents[1] / "src"
if str(_SRC_DIR) not in sys.path:
    sys.path.insert(0, str(_SRC_DIR))

import sounddevice as sd  # noqa: E402
import soundfile as sf  # noqa: E402

from jarvis.voice.audio_capture import get_device_info, preprocess_audio  # noqa: E402
from jarvis.voice.speech_recognition import SpeechRecognizer  # noqa: E402
from jarvis.voice.transcript_validator import validate_transcript  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="J.A.R.V.I.S. Real Audio STT Diagnostic")
    parser.add_argument("--seconds", type=float, default=3.0, help="Recording duration in seconds")
    parser.add_argument("--model", type=str, default="small.en", help="Whisper model size")
    parser.add_argument("--language", type=str, default="en", help="Recognition language")
    parser.add_argument("--playback", action="store_true", help="Play back recorded audio")
    parser.add_argument("--keep", action="store_true", help="Keep temporary WAV file")
    args = parser.parse_args()

    dev_name, hw_sr, channels = get_device_info(None)
    print(f"Device: {dev_name} | Hardware SR: {hw_sr} Hz | Channels: {channels}")
    print(f"Speak now for {args.seconds:.1f}s...")
    raw = sd.rec(int(hw_sr * args.seconds), samplerate=hw_sr, channels=channels, dtype="float32")
    sd.wait()

    audio, diag = preprocess_audio(raw, orig_sr=hw_sr, device_name=dev_name)
    print(
        f"Preprocessed: dur={diag.duration_seconds}s | rms={diag.rms_level:.4f} | "
        f"peak={diag.peak_level:.3f} | quiet={diag.is_too_quiet} | clipped={diag.is_clipped}"
    )

    tmp_wav = Path(tempfile.gettempdir()) / "jarvis_audio_diagnostic.wav"
    sf.write(str(tmp_wav), audio, 16000)

    if args.playback and audio.size > 0:
        print("Playing back preprocessed 16 kHz audio...")
        sd.play(audio, samplerate=16000)
        sd.wait()

    recognizer = SpeechRecognizer()
    for label, use_hints in [
        ("A. No custom vocabulary", False),
        ("B. With concise prompt + hotwords", True),
    ]:
        print(f"\n--- {label} ---")
        res = recognizer.transcribe_detailed(
            audio,
            model_size=args.model,
            language=args.language,
            use_vocabulary_hints=use_hints,
            recording_id=diag.recording_id,
        )
        for seg in res.segments:
            print(
                f"  Seg #{seg.segment_id}: {seg.start:.2f}s-{seg.end:.2f}s | "
                f"lp={seg.avg_logprob:.3f} | comp={seg.compression_ratio:.2f} | "
                f"no_speech={seg.no_speech_prob:.3f} | {seg.text!r}"
            )
        val = validate_transcript(res.text, res.segments, diag)
        print(f"  Final: {res.text!r} ({res.duration_seconds:.2f}s)")
        print(f"  Validator: {'ACCEPTED' if val.is_valid else 'REJECTED'} — {val.reason}")

    if not args.keep and tmp_wav.exists():
        tmp_wav.unlink(missing_ok=True)
    else:
        print(f"Saved WAV: {tmp_wav}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
