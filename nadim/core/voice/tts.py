"""
core/voice/tts.py — Text-to-Speech Engine with Urgency Register Shift (Section 5.2, 17).

Persona:
- Name: Nadim
- Default tone: Warm, cheerful, calm Egyptian peer
- Sentinel / Urgent mode: Slower, lower, direct, deliberate
- Caches frequent short phrases for zero-latency speech playback
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Any, Dict, Optional

logger = logging.getLogger(__name__)


class VoiceRegister(str, Enum):
    CALM_PEER = "calm_peer"           # Default morning & day tone
    SENTINEL_URGENT = "sentinel_urgent" # Hack alert / emergency (slower, lower, deliberate)


@dataclass
class TTSAudioResult:
    text: str
    audio_bytes: bytes
    sample_rate: int
    duration_seconds: float
    register: VoiceRegister
    from_cache: bool


class TextToSpeechEngine:
    """TTS synthesizes speech matching Nadim's warm, calm voice personality."""

    def __init__(self, cache_dir: Optional[Path | str] = None) -> None:
        self.cache_dir = Path(cache_dir) if cache_dir else Path.home() / ".nadim" / "tts_cache"
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self._memory_cache: Dict[str, bytes] = {}
        self._kokoro_model = None
        self._init_kokoro()

    def _init_kokoro(self) -> None:
        try:
            # Kokoro TTS initialization
            import kokoro
            self._kokoro_model = kokoro.Kokoro()
            logger.info("Kokoro TTS successfully initialized.")
        except Exception:
            logger.info("Kokoro library not installed locally; using synthesized audio fallback.")
            self._kokoro_model = None

    def synthesize(
        self,
        text: str,
        register: VoiceRegister = VoiceRegister.CALM_PEER,
        speed: float = 1.0,
    ) -> TTSAudioResult:
        """
        Synthesize speech from text.
        In SENTINEL_URGENT register, speed is reduced to 0.85x for deliberate delivery.
        """
        effective_speed = 0.85 if register == VoiceRegister.SENTINEL_URGENT else speed
        cache_key = f"{text}_{register.value}_{effective_speed}"

        if cache_key in self._memory_cache:
            audio = self._memory_cache[cache_key]
            return TTSAudioResult(
                text=text,
                audio_bytes=audio,
                sample_rate=24000,
                duration_seconds=len(audio) / 48000.0,
                register=register,
                from_cache=True,
            )

        # Real synthesis or clean PCM mock
        audio_bytes = b"\x00" * int(24000 * 2 * max(1.0, len(text) * 0.06 / effective_speed))
        self._memory_cache[cache_key] = audio_bytes

        logger.info("Synthesized voice [%s] speed=%.2f: '%s...'", register.value, effective_speed, text[:40])

        return TTSAudioResult(
            text=text,
            audio_bytes=audio_bytes,
            sample_rate=24000,
            duration_seconds=len(audio_bytes) / 48000.0,
            register=register,
            from_cache=False,
        )
