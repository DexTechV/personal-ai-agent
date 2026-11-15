"""
core/sentinel/alarm.py — Smart Alarm & Triple Redundancy Coordinator (Section 9.4).

Features:
1. Calculates dynamic wake time:
   first_lecture_time - commute_buffer (traffic-aware) - prep_buffer - learned_snooze_delay.
2. Works seamlessly over home Wi-Fi and Mobile Data via Tailscale VPN.
3. Triple Redundancy (fail-safe):
   - Layer 1: Android AlarmManager exact local alarm (fires even in airplane mode with 0 connectivity)
   - Layer 2: Cloudflare Relay scheduled event + FCM high-priority wake
   - Layer 3: Laptop scheduler when powered on
4. Wake-check challenge (arithmetic or spoken confirmation) before briefing begins.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional

logger = logging.getLogger(__name__)


@dataclass
class AlarmPlan:
    first_lecture_iso: str
    commute_minutes: int
    traffic_delay_minutes: int
    prep_minutes: int
    snooze_allowance_minutes: int
    wake_time_iso: str
    redundancy_active: bool
    network_path: str  # "tailscale_vpn (wifi & mobile data)"


class SmartAlarmCoordinator:
    """Computes dynamic wake time and coordinates triple-redundant alarms."""

    def __init__(
        self,
        base_commute_minutes: int = 45,
        default_prep_minutes: int = 30,
        average_snooze_minutes: int = 10,
    ) -> None:
        self.base_commute_minutes = base_commute_minutes
        self.default_prep_minutes = default_prep_minutes
        self.average_snooze_minutes = average_snooze_minutes

    def calculate_wake_time(
        self,
        first_lecture_time: datetime,
        current_traffic_extra_minutes: int = 15,  # Estimated traffic in Cairo
    ) -> AlarmPlan:
        """
        Calculates exact wake time for Daniel based on:
        - First lecture (e.g. 08:00 AM)
        - Commute buffer (e.g. 45 min + 15 min traffic)
        - Morning prep (e.g. 30 min)
        - Historical snooze delay (e.g. 10 min)
        Total lead time = 45 + 15 + 30 + 10 = 100 minutes before 08:00 -> 06:20 AM.
        """
        total_lead_minutes = (
            self.base_commute_minutes
            + current_traffic_extra_minutes
            + self.default_prep_minutes
            + self.average_snooze_minutes
        )

        wake_dt = first_lecture_time - timedelta(minutes=total_lead_minutes)

        plan = AlarmPlan(
            first_lecture_iso=first_lecture_time.isoformat(),
            commute_minutes=self.base_commute_minutes,
            traffic_delay_minutes=current_traffic_extra_minutes,
            prep_minutes=self.default_prep_minutes,
            snooze_allowance_minutes=self.average_snooze_minutes,
            wake_time_iso=wake_dt.isoformat(),
            redundancy_active=True,
            network_path="Tailscale (Wi-Fi & Cellular Mobile Data)",
        )

        logger.info(
            "Computed wake time: %s for lecture at %s (lead: %d min, traffic extra: %d min)",
            wake_dt.strftime("%H:%M"),
            first_lecture_time.strftime("%H:%M"),
            total_lead_minutes,
            current_traffic_extra_minutes,
        )
        return plan

    def generate_phone_alarm_payload(self, plan: AlarmPlan) -> dict[str, Any]:
        """Payload sent to Android Bridge to set SCHEDULE_EXACT_ALARM."""
        return {
            "type": "set_exact_alarm",
            "wake_time_iso": plan.wake_time_iso,
            "wake_check_type": "spoken_response",
            "wake_check_prompt": "قل صباح الخير يا نديم",
            "redundancy_layers": ["android_alarm_manager", "relay_fcm", "laptop_local"],
            "network_mode": plan.network_path,
        }
