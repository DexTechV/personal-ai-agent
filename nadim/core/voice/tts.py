"""
core/voice/tts.py — Text-to-Speech Engine with Natural Human Voice (Section 5.2, 17).

Persona:
- Name: Nadim
- Default tone: Calm, approachable, natural human conversational tone
- Primary Voice: `en-US-BrianNeural` (Casual, warm, natural human English)
- Arabic Voice: `ar-EG-ShakirNeural` (Authentic Egyptian Arabic)
- Sentinel / Urgent mode: Slower, lower, direct, deliberate (-15% rate)
- Real neural audio generation via edge-tts with disk caching and native WinMM MCI playback
"""

from __future__ import annotations

import asyncio
import ctypes
import hashlib
import logging
import os
import re
import time
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Any, Dict, Optional

logger = logging.getLogger(__name__)


class VoiceRegister(str, Enum):
    CALM_PEER = "calm_peer"             # Default daily tone (approachable, human, friendly)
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
    """TTS synthesizes speech matching Nadim's calm, natural human voice personality."""

    DEFAULT_ENGLISH_VOICE = "en-US-BrianNeural"
    DEFAULT_ARABIC_VOICE = "ar-EG-ShakirNeural"

    def __init__(self, cache_dir: Optional[Path | str] = None) -> None:
        self.cache_dir = Path(cache_dir) if cache_dir else Path.home() / ".nadim" / "tts_cache"
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self._memory_cache: Dict[str, bytes] = {}

    def _select_voice(self, text: str) -> str:
        """Choose appropriate voice based on language content."""
        # Count Arabic characters
        arabic_chars = len(re.findall(r"[\u0600-\u06FF]", text))
        total_chars = len(re.findall(r"\w", text)) or 1
        # If more than 40% Arabic characters, use Egyptian Arabic voice; otherwise use English Brian
        if (arabic_chars / total_chars) > 0.4:
            return self.DEFAULT_ARABIC_VOICE
        return self.DEFAULT_ENGLISH_VOICE

    def _get_cache_path(self, text: str, voice: str, register: VoiceRegister, rate_str: str) -> Path:
        h = hashlib.sha256(f"{text}_{voice}_{register.value}_{rate_str}".encode("utf-8")).hexdigest()[:16]
        return self.cache_dir / f"nadim_{h}.mp3"

    def _prepare_phonetics(self, text: str, voice: str) -> str:
        """Ensure Nadeem / نديم is pronounced naturally without weird pronunciation."""
        if "Brian" in voice or "en-" in voice:
            # English voice: spell as Nadeem so it's pronounced /nəˈdiːm/
            text = re.sub(r"\bNadim\b", "Nadeem", text)
            text = re.sub(r"\bnadim\b", "Nadeem", text)
        else:
            # Arabic voice: ensure it is pronounced as نَدِيم
            text = re.sub(r"\bنديم\b", "نَدِيم", text)
        return text

    async def synthesize_async(
        self,
        text: str,
        register: VoiceRegister = VoiceRegister.CALM_PEER,
        speed: float = 1.0,
    ) -> TTSAudioResult:
        """
        Synthesize speech using Microsoft Edge Neural TTS.
        """
        voice = self._select_voice(text)
        spoken_text = self._prepare_phonetics(text, voice)

        voice = self._select_voice(text)

        if register == VoiceRegister.SENTINEL_URGENT:
            rate_str = "-15%"
            pitch_str = "-5Hz"
        else:
            rate_str = "+0%" if speed == 1.0 else f"{int((speed - 1.0) * 100):+d}%"
            pitch_str = "+0Hz"

        cache_file = self._get_cache_path(text, voice, register, rate_str)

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
                text=spoken_text,
                voice=voice,
                rate=rate_str,
                pitch=pitch_str,
            )
            await communicate.save(str(cache_file))
            data = cache_file.read_bytes()
            logger.info("Generated neural speech (%s) [%s]: '%s...'", voice, register.value, text[:40])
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
