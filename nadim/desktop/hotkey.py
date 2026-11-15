"""
desktop/hotkey.py — Global hotkey for Nadim voice activation.

Supports:
  • Push-to-talk (hold key to speak, release to stop)
  • Toggle-to-talk (press to start, press again to stop)
  • Configurable hotkey (default Ctrl+Alt+Space, remappable)

Uses the `keyboard` library for global hook on Windows.
"""

from __future__ import annotations

import logging
import threading
import time
from enum import Enum, auto
from dataclasses import dataclass
from typing import Callable, Optional

import keyboard  # type: ignore[import-untyped]

logger = logging.getLogger(__name__)


class TalkMode(Enum):
    PUSH_TO_TALK = auto()
    TOGGLE_TO_TALK = auto()


@dataclass
class HotkeyConfig:
    hotkey: str = "ctrl+alt+space"
    mode: TalkMode = TalkMode.TOGGLE_TO_TALK
    # Minimum hold time (seconds) in push-to-talk before a release
    # is treated as an intentional stop (debounce short taps).
    min_hold_s: float = 0.15


class HotkeyManager:
    """
    Registers a global hotkey and dispatches voice-activation callbacks.

    Callbacks:
        on_start: called when the user begins talking.
        on_stop:  called when the user stops talking.
    """

    def __init__(
        self,
        config: Optional[HotkeyConfig] = None,
        on_start: Optional[Callable[[], None]] = None,
        on_stop: Optional[Callable[[], None]] = None,
    ) -> None:
        self.config = config or HotkeyConfig()
        self._on_start = on_start or (lambda: None)
        self._on_stop = on_stop or (lambda: None)

        self._active = False  # currently recording
        self._running = False
        self._press_time: float = 0.0
        self._lock = threading.Lock()
        self._hook_handle: Optional[object] = None

    # ── lifecycle ────────────────────────────────────────────────────

    def start(self) -> None:
        """Register the global hotkey."""
        if self._running:
            return
        self._running = True
        self._register()
        logger.info(
            "Hotkey registered: %s (%s)",
            self.config.hotkey,
            self.config.mode.name,
        )

    def stop(self) -> None:
        """Unregister everything."""
        if not self._running:
            return
        self._running = False
        self._unregister()
        if self._active:
            self._active = False
            self._fire_stop()
        logger.info("Hotkey unregistered")

    def remap(self, new_hotkey: str) -> None:
        """Change the hotkey at runtime."""
        was_running = self._running
        if was_running:
            self.stop()
        self.config.hotkey = new_hotkey
        if was_running:
            self.start()
        logger.info("Hotkey remapped → %s", new_hotkey)

    def set_mode(self, mode: TalkMode) -> None:
        """Switch between push-to-talk and toggle-to-talk."""
        if self._active:
            self._active = False
            self._fire_stop()
        self.config.mode = mode
        logger.info("Talk mode → %s", mode.name)

    # ── internal registration ────────────────────────────────────────

    def _register(self) -> None:
        if self.config.mode == TalkMode.PUSH_TO_TALK:
            keyboard.on_press_key(
                self._parse_hotkey_trigger(),
                self._on_key_down,
                suppress=False,
            )
            keyboard.on_release_key(
                self._parse_hotkey_trigger(),
                self._on_key_up,
                suppress=False,
            )
        else:
            keyboard.add_hotkey(
                self.config.hotkey,
                self._on_toggle,
                suppress=False,
            )

    def _unregister(self) -> None:
        try:
            keyboard.unhook_all()
        except Exception:
            pass

    def _parse_hotkey_trigger(self) -> str:
        """
        Extract the non-modifier key from the hotkey combo for
        push-to-talk press/release detection.
        """
        parts = self.config.hotkey.lower().replace(" ", "").split("+")
        modifiers = {"ctrl", "alt", "shift", "win", "cmd", "meta"}
        non_mod = [p for p in parts if p not in modifiers]
        return non_mod[-1] if non_mod else parts[-1]

    def _modifiers_held(self) -> bool:
        """Check that all modifier keys in the combo are currently held."""
        parts = self.config.hotkey.lower().replace(" ", "").split("+")
        modifiers = {"ctrl", "alt", "shift", "win", "cmd", "meta"}
        required = [p for p in parts if p in modifiers]
        for mod in required:
            if not keyboard.is_pressed(mod):
                return False
        return True

    # ── push-to-talk handlers ────────────────────────────────────────

    def _on_key_down(self, event: keyboard.KeyboardEvent) -> None:
        if not self._running:
            return
        if not self._modifiers_held():
            return
        with self._lock:
            if self._active:
                return
            self._press_time = time.monotonic()
            self._active = True
        self._fire_start()

    def _on_key_up(self, event: keyboard.KeyboardEvent) -> None:
        if not self._running:
            return
        with self._lock:
            if not self._active:
                return
            held = time.monotonic() - self._press_time
            if held < self.config.min_hold_s:
                # Debounce: too short, ignore release
                return
            self._active = False
        self._fire_stop()

    # ── toggle-to-talk handler ───────────────────────────────────────

    def _on_toggle(self) -> None:
        if not self._running:
            return
        with self._lock:
            self._active = not self._active
            now_active = self._active
        if now_active:
            self._fire_start()
        else:
            self._fire_stop()

    # ── callbacks ────────────────────────────────────────────────────

    def _fire_start(self) -> None:
        logger.debug("Voice START")
        try:
            self._on_start()
        except Exception:
            logger.exception("on_start callback failed")

    def _fire_stop(self) -> None:
        logger.debug("Voice STOP")
        try:
            self._on_stop()
        except Exception:
            logger.exception("on_stop callback failed")

    # ── properties ───────────────────────────────────────────────────

    @property
    def is_active(self) -> bool:
        return self._active
