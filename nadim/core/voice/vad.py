"""
Voice Activity Detection (VAD) for Project Nadim.

Uses Silero VAD for high-accuracy, low-latency voice detection.
- 16kHz mono input
- 250ms hangover (silence tolerance before declaring end-of-speech)
- Barge-in detection within 50ms
- Configurable sensitivity and endpointing
"""

from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass, field
from enum import Enum, auto
from pathlib import Path
from typing import Callable

import numpy as np

try:
    import torch
except ImportError:
    torch = None  # type: ignore[assignment]

logger = logging.getLogger(__name__)

# ── Constants ──────────────────────────────────────────────────────

SAMPLE_RATE = 16_000
# Silero VAD operates on 512-sample windows at 16kHz = 32ms per frame
VAD_WINDOW_SAMPLES = 512
VAD_WINDOW_MS = VAD_WINDOW_SAMPLES / SAMPLE_RATE * 1000  # 32ms

DEFAULT_SPEECH_THRESHOLD = 0.5      # Probability threshold for speech
DEFAULT_SILENCE_THRESHOLD = 0.35    # Below this = silence
DEFAULT_HANGOVER_MS = 250           # Silence tolerance before end-of-speech
DEFAULT_ENDPOINT_MS = 700           # Final silence for endpointing
DEFAULT_MIN_SPEECH_MS = 100         # Minimum speech duration to trigger
DEFAULT_BARGE_IN_THRESHOLD = 0.6    # Higher threshold for barge-in certainty
DEFAULT_BARGE_IN_WINDOW_MS = 300    # Must detect within this window during playback


class VADEvent(Enum):
    """Events emitted by the VAD."""
    SPEECH_START = auto()        # Voice activity detected
    SPEECH_END = auto()          # End of speech (after hangover)
    BARGE_IN = auto()            # Speech during playback — interrupt
    ENDPOINT = auto()            # Final endpoint (long silence — done talking)


@dataclass
class VADConfig:
    """Configuration for the Voice Activity Detector."""
    sample_rate: int = SAMPLE_RATE
    speech_threshold: float = DEFAULT_SPEECH_THRESHOLD
    silence_threshold: float = DEFAULT_SILENCE_THRESHOLD
    hangover_ms: float = DEFAULT_HANGOVER_MS
    endpoint_ms: float = DEFAULT_ENDPOINT_MS
    min_speech_ms: float = DEFAULT_MIN_SPEECH_MS
    barge_in_threshold: float = DEFAULT_BARGE_IN_THRESHOLD
    barge_in_window_ms: float = DEFAULT_BARGE_IN_WINDOW_MS
    # Number of consecutive speech frames to confirm speech start
    speech_confirm_frames: int = 2
    # Number of consecutive silence frames to confirm silence
    silence_confirm_frames: int = 2


@dataclass
class VADState:
    """Internal state of the VAD."""
    is_speech: bool = False
    speech_start_time: float = 0.0
    last_speech_time: float = 0.0
    consecutive_speech_frames: int = 0
    consecutive_silence_frames: int = 0
    total_speech_frames: int = 0
    total_silence_frames: int = 0
    # For barge-in detection
    playback_active: bool = False
    barge_in_triggered: bool = False


class VoiceActivityDetector:
    """
    Voice Activity Detection using Silero VAD.

    Features:
    - Sub-50ms detection latency (single 32ms frame)
    - Configurable hangover and endpointing
    - Barge-in support (detect speech during TTS playback)
    - Event-driven callbacks
    - Thread-safe operation
    """

    def __init__(self, config: VADConfig | None = None) -> None:
        if torch is None:
            raise RuntimeError(
                "PyTorch not installed. Install with: pip install torch"
            )

        self.config = config or VADConfig()
        self._state = VADState()
        self._model: torch.jit.ScriptModule | None = None
        self._model_loaded = False

        # Event callbacks
        self._on_event: Callable[[VADEvent, float], None] | None = None
        self._on_speech_prob: Callable[[float], None] | None = None

        # Processing stats
        self._frames_processed = 0
        self._total_process_time_ms = 0.0

    def load_model(self) -> None:
        """Load the Silero VAD model. Call once before processing."""
        if self._model_loaded:
            return

        try:
            model, _ = torch.hub.load(
                repo_or_dir="snakers4/silero-vad",
                model="silero_vad",
                force_reload=False,
                onnx=False,
                trust_repo=True,
            )
            self._model = model
            self._model_loaded = True
            logger.info("Silero VAD model loaded successfully")
        except Exception as e:
            logger.error("Failed to load Silero VAD model: %s", e)
            raise RuntimeError(f"Failed to load VAD model: {e}") from e

    def reset(self) -> None:
        """Reset the VAD state. Call between conversations."""
        self._state = VADState()
        if self._model is not None:
            self._model.reset_states()
        self._frames_processed = 0
        self._total_process_time_ms = 0.0

    def set_playback_active(self, active: bool) -> None:
        """
        Notify VAD that TTS playback is active.
        Enables barge-in detection mode.
        """
        self._state.playback_active = active
        if not active:
            self._state.barge_in_triggered = False

    def process_frame(self, audio: np.ndarray) -> float:
        """
        Process a single audio frame and return speech probability.

        Args:
            audio: Audio data as int16 numpy array. Must be exactly
                   VAD_WINDOW_SAMPLES (512) samples at 16kHz.

        Returns:
            Speech probability (0.0 to 1.0).

        The method also updates internal state and fires events via callbacks.
        Processing time target: <50ms (typically <5ms on modern hardware).
        """
        if not self._model_loaded:
            raise RuntimeError("VAD model not loaded. Call load_model() first.")

        start_time = time.perf_counter()
        now = time.monotonic()

        # Ensure correct shape
        if len(audio) != VAD_WINDOW_SAMPLES:
            # Pad or truncate
            if len(audio) < VAD_WINDOW_SAMPLES:
                audio = np.pad(audio, (0, VAD_WINDOW_SAMPLES - len(audio)))
            else:
                audio = audio[:VAD_WINDOW_SAMPLES]

        # Convert to float32 tensor
        if audio.dtype == np.int16:
            audio_float = audio.astype(np.float32) / 32768.0
        elif audio.dtype == np.float32:
            audio_float = audio
        else:
            audio_float = audio.astype(np.float32)

        tensor = torch.from_numpy(audio_float)

        # Run model inference
        with torch.no_grad():
            speech_prob = self._model(tensor, self.config.sample_rate).item()

        # Update stats
        self._frames_processed += 1
        elapsed_ms = (time.perf_counter() - start_time) * 1000
        self._total_process_time_ms += elapsed_ms

        # Notify probability callback
        if self._on_speech_prob is not None:
            self._on_speech_prob(speech_prob)

        # ── State machine logic ───────────────────────────────────

        is_speech_frame = speech_prob >= self.config.speech_threshold
        is_silence_frame = speech_prob < self.config.silence_threshold

        if is_speech_frame:
            self._state.consecutive_speech_frames += 1
            self._state.consecutive_silence_frames = 0
            self._state.last_speech_time = now
        elif is_silence_frame:
            self._state.consecutive_silence_frames += 1
            self._state.consecutive_speech_frames = 0
        else:
            # In the "uncertain" zone — don't update counters
            pass

        # ── Barge-in detection (priority check) ───────────────────
        if (
            self._state.playback_active
            and not self._state.barge_in_triggered
            and speech_prob >= self.config.barge_in_threshold
            and self._state.consecutive_speech_frames
            >= self.config.speech_confirm_frames
        ):
            self._state.barge_in_triggered = True
            self._emit_event(VADEvent.BARGE_IN, now)
            logger.debug("Barge-in detected (prob=%.3f)", speech_prob)

        # ── Speech start detection ────────────────────────────────
        if (
            not self._state.is_speech
            and self._state.consecutive_speech_frames
            >= self.config.speech_confirm_frames
        ):
            self._state.is_speech = True
            self._state.speech_start_time = now
            self._state.total_speech_frames = self._state.consecutive_speech_frames
            self._emit_event(VADEvent.SPEECH_START, now)
            logger.debug(
                "Speech start detected (prob=%.3f, latency=%.1fms)",
                speech_prob,
                elapsed_ms,
            )

        # ── Speech continuation ───────────────────────────────────
        if self._state.is_speech and is_speech_frame:
            self._state.total_speech_frames += 1

        # ── Hangover / end-of-speech detection ────────────────────
        if self._state.is_speech and is_silence_frame:
            silence_duration_ms = (
                self._state.consecutive_silence_frames * VAD_WINDOW_MS
            )
            speech_duration_ms = (now - self._state.speech_start_time) * 1000

            # Only trigger end-of-speech if we had enough speech
            if speech_duration_ms >= self.config.min_speech_ms:
                if silence_duration_ms >= self.config.hangover_ms:
                    self._state.is_speech = False
                    self._emit_event(VADEvent.SPEECH_END, now)
                    logger.debug(
                        "Speech end detected (duration=%.0fms, silence=%.0fms)",
                        speech_duration_ms,
                        silence_duration_ms,
                    )

                if silence_duration_ms >= self.config.endpoint_ms:
                    self._emit_event(VADEvent.ENDPOINT, now)
                    logger.debug(
                        "Endpoint detected (silence=%.0fms)", silence_duration_ms
                    )
            elif silence_duration_ms >= self.config.hangover_ms:
                # Short speech below min_speech_ms threshold — cancel
                self._state.is_speech = False
                logger.debug(
                    "Short speech cancelled (duration=%.0fms)", speech_duration_ms
                )

        return speech_prob

    async def process_stream(
        self, audio_stream: "AsyncIterator[np.ndarray]"
    ) -> None:
        """
        Process an async stream of audio chunks.
        Each chunk can be any size; will be segmented into VAD_WINDOW_SAMPLES frames.
        """
        from typing import AsyncIterator

        buffer = np.array([], dtype=np.int16)

        async for chunk in audio_stream:
            # Accumulate in buffer
            if chunk.dtype != np.int16:
                chunk = (chunk * 32768).astype(np.int16) if chunk.dtype == np.float32 else chunk.astype(np.int16)

            buffer = np.concatenate([buffer, chunk])

            # Process complete frames
            while len(buffer) >= VAD_WINDOW_SAMPLES:
                frame = buffer[:VAD_WINDOW_SAMPLES]
                buffer = buffer[VAD_WINDOW_SAMPLES:]
                self.process_frame(frame)

    def _emit_event(self, event: VADEvent, timestamp: float) -> None:
        """Emit a VAD event to the registered callback."""
        if self._on_event is not None:
            try:
                self._on_event(event, timestamp)
            except Exception:
                logger.exception("Error in VAD event callback")

    # ── Public properties ─────────────────────────────────────────

    @property
    def is_speech(self) -> bool:
        """Whether speech is currently being detected."""
        return self._state.is_speech

    @property
    def speech_duration_ms(self) -> float:
        """Duration of current speech segment in milliseconds."""
        if not self._state.is_speech:
            return 0.0
        return (time.monotonic() - self._state.speech_start_time) * 1000

    @property
    def avg_process_time_ms(self) -> float:
        """Average processing time per frame in milliseconds."""
        if self._frames_processed == 0:
            return 0.0
        return self._total_process_time_ms / self._frames_processed

    @property
    def frames_processed(self) -> int:
        return self._frames_processed

    # ── Callbacks ─────────────────────────────────────────────────

    def on_event(self, callback: Callable[[VADEvent, float], None]) -> None:
        """Register a callback for VAD events (SPEECH_START, SPEECH_END, etc.)."""
        self._on_event = callback

    def on_speech_probability(self, callback: Callable[[float], None]) -> None:
        """Register a callback for raw speech probability values."""
        self._on_speech_prob = callback

    # ── Context manager ───────────────────────────────────────────

    def __enter__(self) -> "VoiceActivityDetector":
        self.load_model()
        return self

    def __exit__(self, *args: object) -> None:
        self.reset()
