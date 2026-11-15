"""
Audio I/O management for Project Nadim.

Handles microphone capture (16kHz mono) and speaker playback.
Uses sounddevice for cross-platform audio with low latency.
"""

from __future__ import annotations

import asyncio
import logging
import queue
import threading
from dataclasses import dataclass, field
from enum import Enum, auto
from typing import AsyncIterator, Callable

import numpy as np

try:
    import sounddevice as sd
except ImportError:
    sd = None  # type: ignore[assignment]

logger = logging.getLogger(__name__)

# ── Constants ──────────────────────────────────────────────────────

INPUT_SAMPLE_RATE = 16_000       # 16 kHz mono for VAD/STT
INPUT_CHANNELS = 1
INPUT_DTYPE = "int16"
INPUT_BLOCK_SIZE = 512           # ~32ms at 16kHz — good for real-time VAD

OUTPUT_SAMPLE_RATE = 24_000      # Standard for TTS output (kokoro default)
OUTPUT_CHANNELS = 1
OUTPUT_DTYPE = "float32"
OUTPUT_BLOCK_SIZE = 1024


class AudioDeviceError(Exception):
    """Raised when audio device is unavailable or misconfigured."""


# ── Data Classes ───────────────────────────────────────────────────

@dataclass
class AudioDeviceInfo:
    """Information about an audio device."""
    index: int
    name: str
    max_input_channels: int
    max_output_channels: int
    default_sample_rate: float
    is_default_input: bool = False
    is_default_output: bool = False


@dataclass
class AudioChunk:
    """A chunk of audio data with metadata."""
    data: np.ndarray
    sample_rate: int
    channels: int
    timestamp_ms: float = 0.0


# ── Audio Input (Microphone Capture) ──────────────────────────────

class AudioInput:
    """
    Captures audio from the microphone at 16kHz mono.

    Provides both synchronous (queue-based) and async (iterator) interfaces.
    Thread-safe: the sounddevice callback runs in a separate thread.
    """

    def __init__(
        self,
        sample_rate: int = INPUT_SAMPLE_RATE,
        channels: int = INPUT_CHANNELS,
        block_size: int = INPUT_BLOCK_SIZE,
        device: int | str | None = None,
        max_queue_size: int = 200,
    ) -> None:
        if sd is None:
            raise AudioDeviceError(
                "sounddevice not installed. Install with: pip install sounddevice"
            )

        self.sample_rate = sample_rate
        self.channels = channels
        self.block_size = block_size
        self.device = device
        self._queue: queue.Queue[np.ndarray] = queue.Queue(maxsize=max_queue_size)
        self._stream: sd.InputStream | None = None
        self._running = False
        self._lock = threading.Lock()
        self._overflow_count = 0
        self._on_audio: Callable[[np.ndarray], None] | None = None
        self._loop: asyncio.AbstractEventLoop | None = None

    def _audio_callback(
        self,
        indata: np.ndarray,
        frames: int,
        time_info: object,
        status: sd.CallbackFlags,
    ) -> None:
        """Called by sounddevice from the audio thread."""
        if status:
            if status.input_overflow:
                self._overflow_count += 1
                if self._overflow_count % 100 == 1:
                    logger.warning(
                        "Audio input overflow (count=%d)", self._overflow_count
                    )

        # Copy the data since the buffer may be reused
        audio_data = indata[:, 0].copy() if indata.ndim > 1 else indata.copy().flatten()

        # Push to queue (non-blocking)
        try:
            self._queue.put_nowait(audio_data)
        except queue.Full:
            # Drop oldest to keep latency low
            try:
                self._queue.get_nowait()
            except queue.Empty:
                pass
            try:
                self._queue.put_nowait(audio_data)
            except queue.Full:
                pass

        # Direct callback if registered
        if self._on_audio is not None:
            try:
                self._on_audio(audio_data)
            except Exception:
                logger.exception("Error in audio callback")

    def start(self) -> None:
        """Start capturing audio from the microphone."""
        with self._lock:
            if self._running:
                return

            try:
                self._stream = sd.InputStream(
                    samplerate=self.sample_rate,
                    channels=self.channels,
                    dtype=INPUT_DTYPE,
                    blocksize=self.block_size,
                    device=self.device,
                    callback=self._audio_callback,
                )
                self._stream.start()
                self._running = True
                self._overflow_count = 0
                logger.info(
                    "Audio input started: %dHz, %dch, block=%d, device=%s",
                    self.sample_rate,
                    self.channels,
                    self.block_size,
                    self.device or "default",
                )
            except sd.PortAudioError as e:
                raise AudioDeviceError(f"Failed to open audio input: {e}") from e

    def stop(self) -> None:
        """Stop capturing audio."""
        with self._lock:
            if not self._running:
                return
            self._running = False
            if self._stream is not None:
                try:
                    self._stream.stop()
                    self._stream.close()
                except Exception:
                    logger.exception("Error stopping audio input stream")
                self._stream = None
            # Drain queue
            while not self._queue.empty():
                try:
                    self._queue.get_nowait()
                except queue.Empty:
                    break
            logger.info("Audio input stopped")

    @property
    def is_running(self) -> bool:
        return self._running

    def read_chunk(self, timeout: float = 0.1) -> np.ndarray | None:
        """
        Read one chunk from the queue (blocking with timeout).
        Returns None if no data available within timeout.
        """
        try:
            return self._queue.get(timeout=timeout)
        except queue.Empty:
            return None

    def read_available(self) -> list[np.ndarray]:
        """Read all currently available chunks from the queue (non-blocking)."""
        chunks: list[np.ndarray] = []
        while True:
            try:
                chunks.append(self._queue.get_nowait())
            except queue.Empty:
                break
        return chunks

    async def stream(self) -> AsyncIterator[np.ndarray]:
        """
        Async iterator that yields audio chunks as they arrive.
        Yields int16 numpy arrays of shape (block_size,).
        """
        loop = asyncio.get_running_loop()
        while self._running:
            chunk = await loop.run_in_executor(None, self.read_chunk, 0.05)
            if chunk is not None:
                yield chunk

    def set_callback(self, callback: Callable[[np.ndarray], None] | None) -> None:
        """
        Register a direct callback for audio data.
        Called from the audio thread — keep it fast!
        """
        self._on_audio = callback

    def __enter__(self) -> "AudioInput":
        self.start()
        return self

    def __exit__(self, *args: object) -> None:
        self.stop()


# ── Audio Output (Speaker Playback) ──────────────────────────────

class PlaybackState(Enum):
    IDLE = auto()
    PLAYING = auto()
    STOPPING = auto()


class AudioOutput:
    """
    Plays audio through the speaker.

    Supports:
    - Streaming playback (feed chunks as they arrive from TTS)
    - Immediate stop for barge-in support
    - Non-blocking playback via background thread
    """

    def __init__(
        self,
        sample_rate: int = OUTPUT_SAMPLE_RATE,
        channels: int = OUTPUT_CHANNELS,
        block_size: int = OUTPUT_BLOCK_SIZE,
        device: int | str | None = None,
        max_queue_size: int = 500,
    ) -> None:
        if sd is None:
            raise AudioDeviceError(
                "sounddevice not installed. Install with: pip install sounddevice"
            )

        self.sample_rate = sample_rate
        self.channels = channels
        self.block_size = block_size
        self.device = device
        self._queue: queue.Queue[np.ndarray | None] = queue.Queue(
            maxsize=max_queue_size
        )
        self._stream: sd.OutputStream | None = None
        self._state = PlaybackState.IDLE
        self._lock = threading.Lock()
        self._play_thread: threading.Thread | None = None
        self._stop_event = threading.Event()
        self._underflow_count = 0
        self._on_playback_done: Callable[[], None] | None = None
        self._current_buffer: np.ndarray | None = None
        self._buffer_offset = 0

    def _output_callback(
        self,
        outdata: np.ndarray,
        frames: int,
        time_info: object,
        status: sd.CallbackFlags,
    ) -> None:
        """Called by sounddevice from the audio thread to fill output buffer."""
        if status:
            if status.output_underflow:
                self._underflow_count += 1
                if self._underflow_count % 50 == 1:
                    logger.warning(
                        "Audio output underflow (count=%d)", self._underflow_count
                    )

        if self._stop_event.is_set():
            outdata.fill(0)
            raise sd.CallbackStop()

        filled = 0
        while filled < frames:
            # Try to use current buffer
            if self._current_buffer is not None and self._buffer_offset < len(
                self._current_buffer
            ):
                remaining_in_buffer = len(self._current_buffer) - self._buffer_offset
                needed = frames - filled
                take = min(remaining_in_buffer, needed)
                chunk = self._current_buffer[
                    self._buffer_offset : self._buffer_offset + take
                ]
                outdata[filled : filled + take, 0] = chunk
                self._buffer_offset += take
                filled += take

                if self._buffer_offset >= len(self._current_buffer):
                    self._current_buffer = None
                    self._buffer_offset = 0
            else:
                # Get next chunk from queue
                try:
                    next_chunk = self._queue.get_nowait()
                except queue.Empty:
                    # No more data — fill remainder with silence
                    outdata[filled:, 0] = 0
                    filled = frames
                    # If no more data is coming and queue is empty, we may be done
                    continue

                if next_chunk is None:
                    # Sentinel: end of stream
                    outdata[filled:, 0] = 0
                    raise sd.CallbackStop()

                # Ensure float32
                if next_chunk.dtype != np.float32:
                    next_chunk = next_chunk.astype(np.float32)
                    if np.max(np.abs(next_chunk)) > 1.0:
                        # Likely int16 range, normalize
                        next_chunk = next_chunk / 32768.0

                self._current_buffer = next_chunk.flatten()
                self._buffer_offset = 0

    def _start_stream(self) -> None:
        """Start the output stream."""
        try:
            self._stream = sd.OutputStream(
                samplerate=self.sample_rate,
                channels=self.channels,
                dtype=OUTPUT_DTYPE,
                blocksize=self.block_size,
                device=self.device,
                callback=self._output_callback,
                finished_callback=self._on_stream_finished,
            )
            self._stream.start()
        except sd.PortAudioError as e:
            raise AudioDeviceError(f"Failed to open audio output: {e}") from e

    def _on_stream_finished(self) -> None:
        """Called when the output stream finishes."""
        with self._lock:
            self._state = PlaybackState.IDLE
        if self._on_playback_done is not None:
            try:
                self._on_playback_done()
            except Exception:
                logger.exception("Error in playback done callback")

    def play_buffer(self, audio: np.ndarray, sample_rate: int | None = None) -> None:
        """
        Play an entire audio buffer. Non-blocking — starts playback in background.

        Args:
            audio: Audio data as numpy array (float32, -1.0 to 1.0).
            sample_rate: Sample rate override (resamples if different from output).
        """
        with self._lock:
            if self._state == PlaybackState.PLAYING:
                self.stop_immediate()

            self._state = PlaybackState.PLAYING
            self._stop_event.clear()
            self._underflow_count = 0
            self._current_buffer = None
            self._buffer_offset = 0

            # Drain queue
            while not self._queue.empty():
                try:
                    self._queue.get_nowait()
                except queue.Empty:
                    break

        # Handle sample rate conversion if needed
        if sample_rate and sample_rate != self.sample_rate:
            audio = self._resample(audio, sample_rate, self.sample_rate)

        # Ensure float32
        if audio.dtype != np.float32:
            audio = audio.astype(np.float32)
        if audio.ndim > 1:
            audio = audio.mean(axis=1)  # Mix to mono

        # Break into chunks and enqueue
        chunk_size = self.block_size * 4  # Larger chunks for smoother playback
        for i in range(0, len(audio), chunk_size):
            self._queue.put(audio[i : i + chunk_size])
        self._queue.put(None)  # End-of-stream sentinel

        self._start_stream()

    def feed_chunk(self, chunk: np.ndarray) -> None:
        """
        Feed a chunk for streaming playback (from TTS).
        Call start_streaming() first, then feed chunks, then end_streaming().
        """
        if self._state != PlaybackState.PLAYING:
            return

        if chunk.dtype != np.float32:
            chunk = chunk.astype(np.float32)
        if chunk.ndim > 1:
            chunk = chunk.mean(axis=1)

        try:
            self._queue.put(chunk, timeout=0.5)
        except queue.Full:
            logger.warning("Audio output queue full — dropping chunk")

    def start_streaming(self) -> None:
        """Start streaming playback mode. Feed chunks with feed_chunk()."""
        with self._lock:
            if self._state == PlaybackState.PLAYING:
                self.stop_immediate()

            self._state = PlaybackState.PLAYING
            self._stop_event.clear()
            self._underflow_count = 0
            self._current_buffer = None
            self._buffer_offset = 0

            while not self._queue.empty():
                try:
                    self._queue.get_nowait()
                except queue.Empty:
                    break

        self._start_stream()
        logger.debug("Streaming playback started")

    def end_streaming(self) -> None:
        """Signal end of streaming data. Playback will stop after draining."""
        try:
            self._queue.put(None, timeout=1.0)  # End-of-stream sentinel
        except queue.Full:
            pass

    def stop_immediate(self) -> None:
        """
        Immediately stop playback — used for barge-in.
        Stops within ~one block_size worth of samples.
        """
        self._stop_event.set()

        with self._lock:
            self._state = PlaybackState.STOPPING

        # Drain queue
        while not self._queue.empty():
            try:
                self._queue.get_nowait()
            except queue.Empty:
                break

        self._current_buffer = None
        self._buffer_offset = 0

        if self._stream is not None:
            try:
                self._stream.stop()
                self._stream.close()
            except Exception:
                pass
            self._stream = None

        with self._lock:
            self._state = PlaybackState.IDLE
        logger.debug("Playback stopped immediately (barge-in)")

    async def wait_until_done(self, poll_interval: float = 0.05) -> None:
        """Async wait until playback finishes or is stopped."""
        while self._state == PlaybackState.PLAYING:
            await asyncio.sleep(poll_interval)

    @property
    def is_playing(self) -> bool:
        return self._state == PlaybackState.PLAYING

    def set_on_done(self, callback: Callable[[], None] | None) -> None:
        """Register a callback for when playback finishes."""
        self._on_playback_done = callback

    @staticmethod
    def _resample(
        audio: np.ndarray, from_rate: int, to_rate: int
    ) -> np.ndarray:
        """Simple linear interpolation resampling."""
        if from_rate == to_rate:
            return audio
        ratio = to_rate / from_rate
        new_length = int(len(audio) * ratio)
        indices = np.linspace(0, len(audio) - 1, new_length)
        return np.interp(indices, np.arange(len(audio)), audio).astype(np.float32)

    def __enter__(self) -> "AudioOutput":
        return self

    def __exit__(self, *args: object) -> None:
        self.stop_immediate()


# ── Device Enumeration ────────────────────────────────────────────

def list_audio_devices() -> list[AudioDeviceInfo]:
    """List all available audio devices."""
    if sd is None:
        raise AudioDeviceError("sounddevice not installed")

    devices: list[AudioDeviceInfo] = []
    default_input = sd.default.device[0]
    default_output = sd.default.device[1]

    for i, dev in enumerate(sd.query_devices()):
        devices.append(
            AudioDeviceInfo(
                index=i,
                name=dev["name"],
                max_input_channels=dev["max_input_channels"],
                max_output_channels=dev["max_output_channels"],
                default_sample_rate=dev["default_samplerate"],
                is_default_input=(i == default_input),
                is_default_output=(i == default_output),
            )
        )
    return devices


def get_default_input_device() -> AudioDeviceInfo | None:
    """Get the default input (microphone) device."""
    for dev in list_audio_devices():
        if dev.is_default_input and dev.max_input_channels > 0:
            return dev
    return None


def get_default_output_device() -> AudioDeviceInfo | None:
    """Get the default output (speaker) device."""
    for dev in list_audio_devices():
        if dev.is_default_output and dev.max_output_channels > 0:
            return dev
    return None
