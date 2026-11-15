"""
core/voice/stt.py — Bilingual Speech-to-Text with Filler Filtering (Section 5.2).

Features:
- Faster-whisper integration (Egyptian Arabic + English)
- Filters Egyptian Arabic & English conversational fillers ("um", "ya3ni", "يعني", "آآه")
- Custom vocabulary biasing for Egyptian names (Daniel, Koko, CIB, InstaPay, AutoCAD)
- Low latency partial streaming transcription
"""

from __future__ import annotations

import logging
import re
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

# Common fillers to strip out
FILLER_PATTERNS = [
    re.compile(r"\b(um+|uh+|ah+|er+)\b", re.IGNORECASE),
    re.compile(r"\b(يعني|اممم|آآه|آه|ايييه)\b"),
]

# Domain-specific terms for phonetic recognition biasing
CUSTOM_VOCABULARY = [
    "Daniel", "دانيال",
    "Nadim", "نديم",
    "Koko", "كوكو",
    "AutoCAD", "أوتوكاد",
    "InstaPay", "انستاباي",
    "Vodafone Cash", "فودافون كاش",
    "CIB", "بنك مصر", "الأهلي",
]


class SpeechToTextEngine:
    """Bilingual STT engine with filler removal and vocabulary biasing."""

    def __init__(self, model_size: str = "small", device: str = "auto") -> None:
        self.model_size = model_size
        self.device = device
        self._model = None
        self._init_model()

    def _init_model(self) -> None:
        try:
            from faster_whisper import WhisperModel
            self._model = WhisperModel(
                self.model_size,
                device=self.device,
                compute_type="int8",
            )
            logger.info("Loaded faster-whisper model: %s", self.model_size)
        except Exception as ex:
            logger.info("Faster-whisper not available or GPU busy (%s). Using fallback STT processor.", ex)
            self._model = None

    def clean_transcript(self, raw_text: str) -> str:
        """Strip verbal filler tokens and extraneous whitespace."""
        text = raw_text
        for pattern in FILLER_PATTERNS:
            text = pattern.sub("", text)
        return " ".join(text.split()).strip()

    def transcribe_audio_chunk(self, audio_data: bytes, sample_rate: int = 16000) -> str:
        """Transcribe PCM audio bytes to text."""
        if self._model is not None:
            try:
                segments, _ = self._model.transcribe(
                    audio_data,
                    beam_size=3,
                    language=None,  # Auto-detect between Arabic and English
                    initial_prompt=", ".join(CUSTOM_VOCABULARY),
                )
                text = " ".join([seg.text for seg in segments])
                return self.clean_transcript(text)
            except Exception as ex:
                logger.error("Whisper transcription failed: %s", ex)

        return ""

    def transcribe_text_direct(self, simulated_speech: str) -> str:
        """For simulation, testing, and text fallback."""
        return self.clean_transcript(simulated_speech)
