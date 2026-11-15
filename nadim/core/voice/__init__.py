# Core voice package — Project Nadim
# Voice pipeline: VAD → STT → LLM → TTS orchestration
# Persona: Nadim — Egyptian, warm, cheerful, calm, bilingual (Arabic/English)

from core.voice.pipeline import VoicePipeline, PipelineState
from core.voice.vad import VoiceActivityDetector
from core.voice.stt import SpeechToTextEngine
from core.voice.tts import TextToSpeechEngine, VoiceRegister

__all__ = [
    "VoicePipeline",
    "PipelineState",
    "VoiceActivityDetector",
    "SpeechToTextEngine",
    "TextToSpeechEngine",
    "VoiceRegister",
]
