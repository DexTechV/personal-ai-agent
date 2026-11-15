"""
tests/test_cloud_and_voice.py — Verify Cloud Inference Engine and Neural Voice TTS.
"""

from __future__ import annotations

import unittest
from core.agent.cloud_engine import CloudInferenceClient
from core.voice.tts import TextToSpeechEngine, VoiceRegister


class TestCloudAndVoice(unittest.TestCase):
    def test_cloud_engine_init(self):
        client = CloudInferenceClient()
        self.assertIsNotNone(client)
        # Should gracefully handle missing keys
        if not client.api_key:
            res = client.generate("Hello")
            self.assertIsNone(res)

    def test_voice_tts_synthesis(self):
        tts = TextToSpeechEngine()
        # Fast test with short phrase
        res = tts.synthesize("صباح الخير يا داني", register=VoiceRegister.CALM_PEER)
        self.assertIsNotNone(res)
        self.assertTrue(len(res.audio_bytes) > 0)
        self.assertEqual(res.register, VoiceRegister.CALM_PEER)


if __name__ == "__main__":
    unittest.main()
