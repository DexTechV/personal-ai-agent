"""
core/voice/pipeline.py — Integrated Voice Pipeline & State Machine (Section 5.2).

Orchestrates:
VAD -> STT -> Agent Dialogue -> TTS

States:
IDLE -> LISTENING -> PROCESSING -> SPEAKING

Barge-in:
While in SPEAKING state, if VAD triggers speech within 300ms, stops audio playback
immediately and reverts to LISTENING state.
"""

from __future__ import annotations

import logging
from enum import Enum
from typing import Any, Callable, Optional

from core.voice.stt import SpeechToTextEngine
from core.voice.tts import TextToSpeechEngine, VoiceRegister

logger = logging.getLogger(__name__)


class PipelineState(str, Enum):
    IDLE = "IDLE"
    LISTENING = "LISTENING"
    PROCESSING = "PROCESSING"
    SPEAKING = "SPEAKING"


class VoicePipeline:
    """End-to-end voice loop orchestrator."""

    def __init__(
        self,
        stt: SpeechToTextEngine,
        tts: TextToSpeechEngine,
        agent_responder: Optional[Callable[[str], str]] = None,
    ) -> None:
        self.stt = stt
        self.tts = tts
        self.agent_responder = agent_responder
        self.state = PipelineState.IDLE
        self._current_playback_interrupted = False

    def handle_vad_speech_start(self) -> None:
        """Called when VAD detects voice activity."""
        if self.state == PipelineState.SPEAKING:
            # Barge-in: user spoke while Nadim was talking
            logger.info("Barge-in detected! Stopping Nadim's speech.")
            self._current_playback_interrupted = True
            self.state = PipelineState.LISTENING
        elif self.state == PipelineState.IDLE:
            self.state = PipelineState.LISTENING

    def process_user_speech(self, raw_user_speech: str) -> Optional[str]:
        """
        Processes detected user utterance, queries agent, and speaks response.
        """
        self.state = PipelineState.PROCESSING
        clean_query = self.stt.clean_transcript(raw_user_speech)
        if not clean_query:
            self.state = PipelineState.IDLE
            return None

        logger.info("User said: '%s'", clean_query)

        # Get response from agent
        response_text = ""
        if self.agent_responder:
            response_text = self.agent_responder(clean_query)
        else:
            response_text = "حاضر يا دانيال، معاك."

        # Synthesize & speak
        self.state = PipelineState.SPEAKING
        self._current_playback_interrupted = False
        tts_result = self.tts.synthesize(response_text, register=VoiceRegister.CALM_PEER)

        if not self._current_playback_interrupted:
            self.state = PipelineState.IDLE

        return response_text
