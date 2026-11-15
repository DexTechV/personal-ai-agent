"""
core/channels/telegram.py — Native Telegram Bot Bridge for Mobile Phone Access.

Enables Daniel to interact with Nadeem on his phone from anywhere:
- Text and Voice Chat anywhere on Cellular Data or Wi-Fi
- Sends voice notes using Nadeem's calm, natural human voice (en-US-BrianNeural)
- Morning Wake-Up briefing delivered directly to Daniel's Telegram
- Emergency Sentinel Push Alerts delivered to lock screen
- Powered by `httpx` long-polling (zero external telegram dependencies)
"""

from __future__ import annotations

import asyncio
import logging
import os
import threading
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

import httpx

logger = logging.getLogger(__name__)


class TelegramBridge:
    """Lightweight, resilient Telegram Bot bridge for mobile interaction."""

    def __init__(
        self,
        bot_token: Optional[str] = None,
        on_message_callback: Optional[Callable[[str, int, str], str]] = None,
        voice_engine: Optional[Any] = None,
    ) -> None:
        self.bot_token = bot_token or os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
        self.on_message = on_message_callback
        self.voice_engine = voice_engine
        self.last_update_id = 0
        self.primary_chat_id: Optional[int] = None
        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None

    @property
    def api_base(self) -> str:
        return f"https://api.telegram.org/bot{self.bot_token}"

    def start(self) -> bool:
        """Start polling in a background thread."""
        if not self.bot_token:
            logger.warning("No TELEGRAM_BOT_TOKEN provided. Telegram mobile bridge inactive.")
            return False

        if self._thread is not None and self._thread.is_alive():
            return True

        self._stop_event.clear()
        self._thread = threading.Thread(target=self._poll_loop, daemon=True)
        self._thread.start()
        logger.info("Telegram mobile bridge started.")
        return True

    def stop(self) -> None:
        """Stop polling."""
        self._stop_event.set()
        if self._thread is not None:
            self._thread.join(timeout=3.0)
            self._thread = None

    def send_message(self, chat_id: int, text: str) -> bool:
        """Send a text message to Daniel's phone."""
        if not self.bot_token:
            return False
        url = f"{self.api_base}/sendMessage"
        try:
            with httpx.Client(timeout=10.0) as client:
                res = client.post(url, json={"chat_id": chat_id, "text": text})
                return res.status_code == 200
        except Exception as exc:
            logger.error("Failed to send Telegram message: %s", exc)
            return False

    def send_voice(self, chat_id: int, audio_path: str, caption: str = "") -> bool:
        """Send a voice note to Daniel's phone."""
        if not self.bot_token or not os.path.exists(audio_path):
            return False
        url = f"{self.api_base}/sendVoice"
        try:
            with open(audio_path, "rb") as f:
                files = {"voice": f}
                data = {"chat_id": chat_id}
                if caption:
                    data["caption"] = caption
                with httpx.Client(timeout=30.0) as client:
                    res = client.post(url, data=data, files=files)
                    return res.status_code == 200
        except Exception as exc:
            logger.error("Failed to send Telegram voice: %s", exc)
            return False

    def send_alert_to_daniel(self, text: str, send_voice_too: bool = True) -> bool:
        """Send proactive alert / morning brief / sentinel call to Daniel's phone."""
        if not self.primary_chat_id:
            logger.warning("Daniel has not messaged the bot yet; primary_chat_id unknown.")
            return False

        self.send_message(self.primary_chat_id, f"🚨 **[Nadeem Alert]**\n\n{text}")

        if send_voice_too and self.voice_engine:
            try:
                res = self.voice_engine.synthesize(text)
                if res.audio_path and os.path.exists(res.audio_path):
                    self.send_voice(self.primary_chat_id, res.audio_path, caption="Nadeem Spoken Voice Note")
            except Exception as e:
                logger.warning("Could not synthesize voice note for alert: %s", e)

        return True

    def _poll_loop(self) -> None:
        """Long-polling update loop."""
        while not self._stop_event.is_set():
            try:
                url = f"{self.api_base}/getUpdates"
                params = {"offset": self.last_update_id + 1, "timeout": 15}
                with httpx.Client(timeout=25.0) as client:
                    resp = client.get(url, params=params)
                    if resp.status_code != 200:
                        time.sleep(2)
                        continue

                    data = resp.json()
                    for update in data.get("result", []):
                        self.last_update_id = update["update_id"]
                        msg = update.get("message")
                        if not msg:
                            continue

                        chat_id = msg["chat"]["id"]
                        self.primary_chat_id = chat_id
                        text = msg.get("text", "")
                        sender_name = msg.get("from", {}).get("first_name", "Daniel")

                        if not text:
                            continue

                        logger.info("Telegram incoming from %s: '%s'", sender_name, text)

                        # Handle message callback
                        if self.on_message:
                            reply = self.on_message(text, chat_id, sender_name)
                            if reply:
                                self.send_message(chat_id, reply)
                                # If voice engine available, also send natural voice note!
                                if self.voice_engine and len(reply) < 350:
                                    try:
                                        vres = self.voice_engine.synthesize(reply)
                                        if vres.audio_path and os.path.exists(vres.audio_path):
                                            self.send_voice(chat_id, vres.audio_path)
                                    except Exception as ex:
                                        logger.debug("Voice note sending error: %s", ex)
            except Exception as exc:
                if not self._stop_event.is_set():
                    logger.debug("Telegram polling transient error: %s", exc)
                    time.sleep(3)
