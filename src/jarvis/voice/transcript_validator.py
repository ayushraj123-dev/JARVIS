"""Transcript quality-control and Whisper repetition/hallucination detector."""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from typing import Sequence

from jarvis.voice.audio_capture import AudioDiagnostics, MIN_SPEECH_RMS
from jarvis.voice.speech_recognition import SegmentInfo


@dataclass
class TranscriptValidationResult:
    """Decision returned by the post-Whisper transcript validator."""

    is_valid: bool
    reason: str
    flags: list[str] = field(default_factory=list)


def _normalize_clause(text: str) -> str:
    cleaned = re.sub(r"[^\w\s]", " ", text.lower())
    return " ".join(cleaned.split())


def validate_transcript(
    transcript: str,
    segments: Sequence[SegmentInfo],
    audio_metrics: AudioDiagnostics,
) -> TranscriptValidationResult:
    """Validate Whisper transcript against repetition loops, silence hallucinations, and implausible metrics."""
    flags: list[str] = []
    cleaned = (transcript or "").strip()

    if not cleaned:
        return TranscriptValidationResult(
            is_valid=False,
            reason="Empty transcription.",
            flags=["empty_transcript"],
        )

    # 1. Effectively silent audio check
    if audio_metrics.is_too_quiet or audio_metrics.rms_level < MIN_SPEECH_RMS:
        return TranscriptValidationResult(
            is_valid=False,
            reason=(
                f"Microphone input is too quiet (RMS={audio_metrics.rms_level:.4f}). "
                "Please speak louder or move closer to the microphone."
            ),
            flags=["silent_audio"],
        )

    # 2. Segment-level no_speech_prob / compression_ratio checks
    if segments:
        avg_no_speech = sum(s.no_speech_prob for s in segments) / len(segments)
        if avg_no_speech >= 0.75:
            return TranscriptValidationResult(
                is_valid=False,
                reason="Audio appears to contain background noise rather than clear speech.",
                flags=["high_no_speech_prob"],
            )

        norm_segs = [_normalize_clause(s.text) for s in segments if _normalize_clause(s.text)]
        if len(norm_segs) >= 3:
            most_common_seg, seg_count = Counter(norm_segs).most_common(1)[0]
            if most_common_seg and seg_count >= 3 and (seg_count / len(norm_segs)) >= 0.6:
                return TranscriptValidationResult(
                    is_valid=False,
                    reason="Excessive repeated Whisper segments detected.",
                    flags=["repeated_segments"],
                )

    # 3. Repeated complete phrases / clauses (e.g. "Open Downloads, Open Downloads, Open Downloads...")
    clauses = [_normalize_clause(c) for c in re.split(r"[,.;!?\n]+", cleaned) if _normalize_clause(c)]
    multiword_clauses = [c for c in clauses if len(c.split()) >= 2]
    if multiword_clauses:
        _phrase, phrase_count = Counter(multiword_clauses).most_common(1)[0]
        if phrase_count >= 3:
            return TranscriptValidationResult(
                is_valid=False,
                reason="Excessive repeated phrase detected.",
                flags=["repeated_phrase"],
            )

    # 4. Repeated n-grams (2-gram, 3-gram, 4-gram) across the token stream
    tokens = _normalize_clause(cleaned).split()
    if len(tokens) >= 8:
        for n in (2, 3, 4):
            if len(tokens) < n:
                continue
            ngrams = [tuple(tokens[i : i + n]) for i in range(len(tokens) - n + 1)]
            _top_ng, top_count = Counter(ngrams).most_common(1)[0]
            coverage = (top_count * n) / len(tokens)
            if top_count >= 4 or (top_count >= 3 and coverage >= 0.55):
                return TranscriptValidationResult(
                    is_valid=False,
                    reason="Excessive repeated word sequence detected.",
                    flags=[f"repeated_{n}gram"],
                )

    # 5. Implausible text-to-duration ratio (> 28 chars/sec over >= 1.5s)
    if audio_metrics.duration_seconds >= 1.5:
        cps = len(cleaned) / audio_metrics.duration_seconds
        if cps > 28.0:
            flags.append("high_chars_per_sec")
            if any(s.compression_ratio > 2.4 for s in segments):
                return TranscriptValidationResult(
                    is_valid=False,
                    reason="Implausible transcript length and compression ratio for recording duration.",
                    flags=flags + ["high_compression_ratio"],
                )

    return TranscriptValidationResult(
        is_valid=True,
        reason="Transcript passed quality checks.",
        flags=flags,
    )
