"""Fixed, safe replies used when retrieval finds nothing or no language model is reachable.

These contain no invented facts and no prices. They are written in English and Arabic.
"""

from __future__ import annotations

from typing import Mapping, Optional, Sequence


def _ar(language: str) -> bool:
    return str(language).lower().startswith("ar")


def understood_text(understood: Mapping[str, Sequence[str]]) -> str:
    """'Villa · Fifth Settlement' from the resolved entities."""
    order = ("type", "neighborhood", "city", "developer")
    parts = [name for kind in order for name in understood.get(kind, [])]
    return " · ".join(parts)


def no_results_message(
    language: str,
    understood: Optional[Mapping[str, Sequence[str]]] = None,
    did_you_mean: Optional[Mapping[str, Sequence[str]]] = None,
) -> str:
    seen = understood_text(understood or {})
    hints = [name for options in (did_you_mean or {}).values() for name in options][:3]
    if _ar(language):
        text = "لم أجد في بياناتي ما يطابق طلبك"
        text += f" ({seen})." if seen else "."
        text += " لن أخمّن. جرّب توسيع الميزانية، أو منطقة قريبة، أو عدد غرف مختلف، أو راجع كتابة اسم المنطقة."
        if hints:
            text += " هل تقصد: " + "، ".join(hints) + "؟"
        return text + " أخبرني بما تريد تغييره وسأبحث من جديد."
    text = "I couldn't find anything in my data that matches your request"
    text += f" ({seen})." if seen else "."
    text += (" I won't guess. You could widen the budget, try a nearby neighborhood or another city,"
             " change the number of bedrooms, or check the spelling of the area name.")
    if hints:
        text += " Did you mean: " + ", ".join(hints) + "?"
    return text + " Tell me what to change and I'll search again."


def llm_unavailable_message(language: str, has_results: bool) -> str:
    if _ar(language):
        if has_results:
            return ("المساعد الذكي غير متاح مؤقتاً، لذلك أعرض لك أقرب العقارات التي وجدتها في البيانات. "
                    "التفاصيل والأسعار موجودة في كل بطاقة.")
        return ("المساعد الذكي غير متاح مؤقتاً ولم أجد عقاراً مطابقاً في البيانات. "
                "حاول مرة أخرى بعد قليل، أو غيّر المنطقة أو النوع أو الميزانية.")
    if has_results:
        return ("The AI assistant is temporarily unavailable, so here are the closest listings I found "
                "in the data. Details and prices are on each card.")
    return ("The AI assistant is temporarily unavailable and I couldn't find a matching listing in the data. "
            "Please try again in a moment, or change the area, type or budget.")


def empty_reply_message(language: str) -> str:
    if _ar(language):
        return "لم أستطع صياغة رد مناسب. هل يمكنك إعادة صياغة سؤالك أو ذكر المنطقة ونوع العقار والميزانية؟"
    return "I couldn't put together a good answer. Could you rephrase, or tell me the area, property type and budget?"