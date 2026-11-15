"""
core/channels/whatsapp.py — Real WhatsApp Bridge for Project Nadim via Baileys.

Connects directly to Daniel's personal WhatsApp on his phone via QR code scan.
No Business API, no Twilio, no complex Android Studio builds.

Architecture:
- Subprocess running Baileys Node.js bridge (`whatsapp_baileys_bridge/dist/bridge.js`)
- Full bidirectional communication via JSON-lines over stdio
- Auth persistence stored at `~/.nadim/whatsapp_auth`
- Passes incoming messages to DigitalTwinEngine for automatic Egyptian Arabic replies
"""

from __future__ import annotations

import json
import logging
import os
import shutil
import subprocess
import threading
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

logger = logging.getLogger(__name__)

def get_bridge_js() -> Path:
    candidates = [
        Path(__file__).resolve().parent / "whatsapp_baileys_bridge" / "dist" / "bridge.js",
        Path(__file__).resolve().parents[3] / "OpenJarvis" / "src" / "openjarvis" / "channels" / "whatsapp_baileys_bridge" / "dist" / "bridge.js",
        Path(__file__).resolve().parents[2] / "OpenJarvis" / "src" / "openjarvis" / "channels" / "whatsapp_baileys_bridge" / "dist" / "bridge.js",
        Path.cwd() / "OpenJarvis" / "src" / "openjarvis" / "channels" / "whatsapp_baileys_bridge" / "dist" / "bridge.js",
    ]
    for c in candidates:
        if c.exists():
            return c
    return candidates[0]

BRIDGE_JS = get_bridge_js()
DEFAULT_AUTH_DIR = Path.home() / ".nadim" / "whatsapp_auth"


class WhatsAppBridge:
    """Manages the Baileys Node bridge subprocess for WhatsApp."""

    def __init__(
        self,
        auth_dir: Optional[Path | str] = None,
        on_message_callback: Optional[Callable[[Dict[str, Any]], None]] = None,
        on_qr_callback: Optional[Callable[[str], None]] = None,
        on_status_callback: Optional[Callable[[str], None]] = None,
    ) -> None:
        self.auth_dir = Path(auth_dir) if auth_dir else DEFAULT_AUTH_DIR
        self.auth_dir.mkdir(parents=True, exist_ok=True)
        self.on_message = on_message_callback
        self.on_qr = on_qr_callback
        self.on_status = on_status_callback

        self._process: Optional[subprocess.Popen] = None
        self._reader_thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()
        self.is_connected = False
        self.last_qr_data: str = ""

    def start(self) -> bool:
        """Start the Baileys bridge subprocess."""
        if self._process is not None:
            logger.info("WhatsApp bridge is already running.")
            return True

        if not BRIDGE_JS.exists():
            logger.error("Bridge JS not found at %s. Please compile the bridge first.", BRIDGE_JS)
            return False

        if shutil.which("node") is None:
            logger.error("Node.js is not found on PATH.")
            return False

        cmd = [
            "node",
            str(BRIDGE_JS),
            "--auth-dir",
            str(self.auth_dir),
        ]

        logger.info("Starting WhatsApp bridge subprocess: %s", " ".join(cmd))
        self._stop_event.clear()

        try:
            self._process = subprocess.Popen(
                cmd,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                bufsize=1,
            )

            # Start reader threads for stdout (events) and stderr (terminal QR code)
            self._reader_thread = threading.Thread(target=self._stdout_loop, daemon=True)
            self._reader_thread.start()

            self._stderr_thread = threading.Thread(target=self._stderr_loop, daemon=True)
            self._stderr_thread.start()

            return True
        except Exception as exc:
            logger.error("Failed to start WhatsApp bridge process: %s", exc)
            return False

    def stop(self) -> None:
        """Stop the WhatsApp bridge."""
        self._stop_event.set()
        if self._process is not None:
            try:
                self.send_command({"type": "disconnect"})
            except Exception:
                pass
            try:
                self._process.terminate()
                self._process.wait(timeout=3.0)
            except Exception:
                pass
            self._process = None
        self.is_connected = False

    def send_command(self, cmd: Dict[str, Any]) -> None:
        """Send a JSON command to the bridge stdin."""
        if self._process is None or self._process.stdin is None:
            raise RuntimeError("Bridge subprocess is not running.")
        line = json.dumps(cmd, ensure_ascii=False) + "\n"
        self._process.stdin.write(line)
        self._process.stdin.flush()

    def send_message(self, jid: str, text: str) -> bool:
        """Send a WhatsApp text message to any phone number or group JID."""
        try:
            self.send_command({
                "type": "send",
                "jid": jid,
                "text": text,
            })
            logger.info("Sent WhatsApp message to %s: '%s'", jid, text[:40])
            return True
        except Exception as exc:
            logger.error("Failed to send WhatsApp message: %s", exc)
            return False

    def send_voice_note(self, jid: str, audio_path: str | Path) -> bool:
        """Send an audio voice note (PTT) to any WhatsApp chat."""
        try:
            p = Path(audio_path).resolve()
            if not p.exists():
                logger.error("Audio file does not exist: %s", p)
                return False
            self.send_command({
                "type": "send_voice",
                "jid": jid,
                "file": str(p),
            })
            logger.info("Sent WhatsApp voice note to %s: %s", jid, p.name)
            return True
        except Exception as exc:
            logger.error("Failed to send WhatsApp voice note: %s", exc)
            return False

    def _stdout_loop(self) -> None:
        """Process JSON line events from bridge stdout."""
        proc = self._process
        if proc is None or proc.stdout is None:
            return

        for line in proc.stdout:
            if self._stop_event.is_set():
                break
            line = line.strip()
            if not line:
                continue

            try:
                event = json.loads(line)
            except Exception:
                continue

            etype = event.get("type", "")
            if etype == "status":
                status = event.get("status", "")
                self.is_connected = (status == "connected")
                if self.on_status:
                    self.on_status(status)
                logger.info("WhatsApp status: %s", status)

            elif etype == "qr":
                qr_data = event.get("data", "")
                self.last_qr_data = qr_data
                if self.on_qr:
                    self.on_qr(qr_data)

            elif etype == "message":
                logger.info("WhatsApp incoming message from %s: %s", event.get("sender"), event.get("text"))
                if self.on_message:
                    self.on_message(event)

            elif etype == "error":
                logger.warning("WhatsApp bridge error: %s", event.get("message"))

    def _stderr_loop(self) -> None:
        """Print terminal QR code and stderr debug messages."""
        proc = self._process
        if proc is None or proc.stderr is None:
            return

        for line in proc.stderr:
            if self._stop_event.is_set():
                break
            # Print stderr directly so the QR code appears in Daniel's terminal immediately!
            print(line, end="", flush=True)
