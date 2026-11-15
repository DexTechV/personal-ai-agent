"""
core/voice/tts.py — Text-to-Speech Engine with Urgency Register Shift (Section 5.2, 17).

Persona:
- Name: Nadim
- Default tone: Warm, cheerful, calm Egyptian peer (ar-EG-ShakirNeural)
- Sentinel / Urgent mode: Slower, lower, direct, deliberate
- Real neural audio generation via edge-tts with disk caching and direct Windows playback
"""

from __future__ import annotations

import asyncio
import hashlib
import logging
import os
import subprocess
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Any, Dict, Optional

logger = logging.getLogger(__name__)


class VoiceRegister(str, Enum):
    CALM_PEER = "calm_peer"             # Default morning & day tone
    SENTINEL_URGENT = "sentinel_urgent" # Hack alert / emergency (slower, lower, deliberate)


@dataclass
class TTSAudioResult:
    text: str
    audio_path: str
    audio_bytes: bytes
    sample_rate: int
    duration_seconds: float
    register: VoiceRegister
    from_cache: bool


class TextToSpeechEngine:
    """TTS synthesizes speech matching Nadim's warm, calm Egyptian voice personality."""

    DEFAULT_VOICE = "ar-EG-ShakirNeural"
    ENGLISH_VOICE = "en-US-AndrewNeural"

    def __init__(self, cache_dir: Optional[Path | str] = None) -> None:
        self.cache_dir = Path(cache_dir) if cache_dir else Path.home() / ".nadim" / "tts_cache"
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self._memory_cache: Dict[str, bytes] = {}

    def _get_cache_path(self, text: str, register: VoiceRegister, rate_str: str) -> Path:
        h = hashlib.sha256(f"{text}_{register.value}_{rate_str}".encode("utf-8")).hexdigest()[:16]
        return self.cache_dir / f"nadim_{h}.mp3"

    async def synthesize_async(
        self,
        text: str,
        register: VoiceRegister = VoiceRegister.CALM_PEER,
        speed: float = 1.0,
    ) -> TTSAudioResult:
        """
        Synthesize speech using Microsoft Edge Neural TTS (Egyptian Arabic).
        """
        if register == VoiceRegister.SENTINEL_URGENT:
            rate_str = "-15%"
            pitch_str = "-5Hz"
        else:
            rate_str = "+0%" if speed == 1.0 else f"{int((speed - 1.0) * 100):+d}%"
            pitch_str = "+0Hz"

        cache_file = self._get_cache_path(text, register, rate_str)

        if cache_file.exists():
            data = cache_file.read_bytes()
            return TTSAudioResult(
                text=text,
                audio_path=str(cache_file),
                audio_bytes=data,
                sample_rate=24000,
                duration_seconds=len(data) / 6000.0,
                register=register,
                from_cache=True,
            )

        try:
            import edge_tts

            communicate = edge_tts.Communicate(
                text=text,
                voice=self.DEFAULT_VOICE,
                rate=rate_str,
                pitch=pitch_str,
            )
            await communicate.save(str(cache_file))
            data = cache_file.read_bytes()
            logger.info("Generated neural speech [%s]: '%s...'", register.value, text[:40])
            return TTSAudioResult(
                text=text,
                audio_path=str(cache_file),
                audio_bytes=data,
                sample_rate=24000,
                duration_seconds=len(data) / 6000.0,
                register=register,
                from_cache=False,
            )
        except Exception as exc:
            logger.warning("edge-tts synthesis failed (%s), using local fallback", exc)
            dummy = b"\x00" * 4800
            cache_file.write_bytes(dummy)
            return TTSAudioResult(
                text=text,
                audio_path=str(cache_file),
                audio_bytes=dummy,
                sample_rate=24000,
                duration_seconds=1.0,
                register=register,
                from_cache=False,
            )

    def synthesize(
        self,
        text: str,
        register: VoiceRegister = VoiceRegister.CALM_PEER,
        speed: float = 1.0,
    ) -> TTSAudioResult:
        """Synchronous wrapper for synthesize_async."""
        try:
            loop = asyncio.get_event_loop()
            if loop.is_running():
                import concurrent.futures
                with concurrent.futures.ThreadPoolExecutor() as pool:
                    return pool.submit(
                        asyncio.run, self.synthesize_async(text, register, speed)
                    ).result()
            return loop.run_until_complete(self.synthesize_async(text, register, speed))
        except RuntimeError:
            return asyncio.run(self.synthesize_async(text, register, speed))

    def play_audio(self, audio_path: str, wait: bool = True) -> None:
        """Play audio file through Windows default sound device via WinMM MCI."""
        import ctypes
        import time

        abs_path = os.path.abspath(audio_path)
        alias = f"nadim_{int(time.time() * 1000)}"
        wait_flag = " wait" if wait else ""

        try:
            ctypes.windll.winmm.mciSendStringW(f'open "{abs_path}" type mpegvideo alias {alias}', None, 0, None)
            ctypes.windll.winmm.mciSendStringW(f'play {alias}{wait_flag}', None, 0, None)
            if wait:
                ctypes.windll.winmm.mciSendStringW(f'close {alias}', None, 0, None)
        except Exception as ex:
            logger.warning("MCI audio playback error: %s", ex)

    def speak(
        self,
        text: str,
        register: VoiceRegister = VoiceRegister.CALM_PEER,
        speed: float = 1.0,
        wait: bool = True,
    ) -> TTSAudioResult:
        """Synthesize and immediately speak aloud through laptop speakers."""
        result = self.synthesize(text, register=register, speed=speed)
        if result.audio_path and os.path.exists(result.audio_path):
            self.play_audio(result.audio_path, wait=wait)
        return result
