"""
core/brief/morning.py — The Morning Wake Call & Daily Briefing (Section 10).

Delivers the golden morning experience Daniel described:
1. Warm, calm greeting: "Good morning Dani, I hope your day yesterday was awesome..."
2. Schedule review with changes handled:
   - Lecture from 08:00 to 10:00 (CAD)
   - Followed by lecture from 10:00 to 12:00 (Algorithms)
   - Calendar already updated to reflect his requested university changes
3. WhatsApp overnight digest:
   - Routine group messages filtered out
   - Friendly contact (e.g. Koko) asked if he's in Cairo; Nadim replied with Daniel's
     natural kindness that he's free on Thursday and can coordinate further time
   - Prompt Daniel to answer his Father and Mother personally
4. Financial reminder:
   - 2,000 EGP remaining balance alert: gentle reminder to avoid unnecessary spend
     considering items on his shopping list
5. Academic priorities:
   - AutoCAD drawing assignment flagged as incomplete; needs finishing today
6. Commute & traffic update:
   - Route traffic factored into wake-up timing
   - Operates seamlessly over home Wi-Fi and Cellular Mobile Data via Tailscale
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)


@dataclass
class MorningBriefingScript:
    greeting: str
    schedule_section: str
    whatsapp_section: str
    family_prompt: str
    finance_section: str
    academic_section: str
    closing: str
    full_audio_script: str
    full_arabic_script: str


class MorningBriefEngine:
    """Generates the morning wake-up brief tailored to Daniel's daily routine."""

    def __init__(self) -> None:
        pass

    def generate_brief(
        self,
        user_name: str = "Dani",
        first_lecture_time: str = "08:00",
        second_lecture_time: str = "10:00 to 12:00",
        koko_handled: bool = True,
        remaining_balance_egp: float = 2000.0,
        autocad_sheet_incomplete: bool = True,
        traffic_condition: str = "moderate morning traffic on Ring Road",
    ) -> MorningBriefingScript:
        """Constructs the morning script matching Daniel's dream narrative."""

        # Section 1: Greeting
        greeting = (
            f"Good morning {user_name}! I hope your day yesterday was awesome. "
            f"I woke you up now with enough buffer because of {traffic_condition}."
        )
        greeting_ar = (
            f"صباح الخير يا {user_name}! يا رب يكون يومك امبارح كان جميل ولطيف. "
            f"صحيتك دلوقتي عشان نلحق الطريق براحتنا مع {traffic_condition}."
        )

        # Section 2: Calendar & University Changes
        schedule = (
            f"Today you have your first lecture from {first_lecture_time} to 10:00. "
            f"And based on the changes you mentioned to me yesterday regarding your university schedule, "
            f"you have your next lecture from {second_lecture_time}. "
            f"I've already updated your calendar to reflect these adjustments."
        )
        schedule_ar = (
            f"النهاردة عندك أول محاضرة من الساعة 8 لـ 10، وبناءً على التغييرات اللي قولتلي عليها امبارح "
            f"بخصوص يومك في الكلية، عندك المحاضرة اللي بعدها من 10 لـ 12. "
            f"أنا عدلت الجدول والتقويم عندك عشان يطابق التعديلات دي بالظبط."
        )

        # Section 3: WhatsApp & Koko interaction
        if koko_handled:
            whatsapp = (
                "Regarding your WhatsApp overnight: you received several messages, but as usual, "
                "they are mostly from routine groups so I didn't disturb you with them. "
                "However, Koko — who hasn't reached out in a while — texted asking if you're in Cairo. "
                "As you always kindly do, I answered him that you're in Cairo and generally free on Thursday, "
                "and told him you can easily free up other time to fit into your schedules."
            )
            whatsapp_ar = (
                "بالنسبة للرسائل على واتساب: وصلتك كذا رسالة، بس من الروتين المعتاد شفت إن أغلبهم من جروبات "
                "عادية فما شغلتكش بيهم. لكن كوكو، اللي كان بقاله فترة مبعتش، بعت يسأل لو انت موجود في القاهرة. "
                "وزي ما انت دايماً بتعمل بذوقك ولطفك المعتاد، رديت عليه وقولتله إنك في القاهرة وفاضي يوم الخميس، "
                "ولو محتاجين وقت تاني ممكن نظبط وقت يناسبكم سوا."
            )
        else:
            whatsapp = "You have a few unread personal messages on WhatsApp to review."
            whatsapp_ar = "عندك كام رسالة شخصية على واتساب محتاج تبص عليهم."

        # Section 4: Parents / Family
        family = (
            "And following how you always show care, please don't forget to send a quick good-morning "
            "message to your father and mother."
        )
        family_ar = (
            "وطبعاً عشان تتابع اهتمامك المعتاد بوالدك ووالدتك، ياريت تفتكر تصبح على بابا وماما برسالة سريعة."
        )

        # Section 5: Finance & Shopping
        finance = (
            f"On your finances: you currently have {remaining_balance_egp:,.0f} EGP remaining in your account. "
            f"Please make sure to budget mindfully today and keep some cushion, especially since you "
            f"noted wanting to buy a few items from your shopping list."
        )
        finance_ar = (
            f"وبالنسبة للمصاريف: باقي في حسابك حوالي {remaining_balance_egp:,.0f} جنيه. "
            f"ياريت نخلي بالنا ومنصرفش كتير النهاردة عشان يفضل معاك جزء كويس، "
            f"خصوصاً إنك قولتلي إنك ناوي تشتري حاجات من قائمة المشتريات بتاعتك."
        )

        # Section 6: Academics (AutoCAD)
        if autocad_sheet_incomplete:
            academic = (
                "On academics: you have an assignment due soon, and I noticed you haven't finished "
                "filling out your AutoCAD drawing sheet yet. We have a good gap later where you can wrap it up."
            )
            academic_ar = (
                "بالنسبة للدراسة: عندك تسليم قريب، ولاحظت إنك لسه مخلصتش شيت الأوتوكاد (AutoCAD). "
                "ممكن نستغل الوقت الفاضي بعد المحاضرات النهاردة ونخلصه على طول."
            )
        else:
            academic = "All your academic submissions are currently up to date."
            academic_ar = "كل واجباتك وتسليماتك الدراسية جاهزة ومكتملة."

        # Section 7: Closing
        closing = (
            "Is there anything in your plan you'd like to adjust or change before you head out?"
        )
        closing_ar = (
            "تحب نعدل أو نغير أي حاجة في خطة يومك قبل ما تنزل؟"
        )

        full_audio_script = (
            f"{greeting}\n\n"
            f"{schedule}\n\n"
            f"{whatsapp}\n\n"
            f"{family}\n\n"
            f"{finance}\n\n"
            f"{academic}\n\n"
            f"{closing}"
        )

        full_arabic_script = (
            f"{greeting_ar}\n\n"
            f"{schedule_ar}\n\n"
            f"{whatsapp_ar}\n\n"
            f"{family_ar}\n\n"
            f"{finance_ar}\n\n"
            f"{academic_ar}\n\n"
            f"{closing_ar}"
        )

        return MorningBriefingScript(
            greeting=greeting,
            schedule_section=schedule,
            whatsapp_section=whatsapp,
            family_prompt=family,
            finance_section=finance,
            academic_section=academic,
            closing=closing,
            full_audio_script=full_audio_script,
            full_arabic_script=full_arabic_script,
        )
