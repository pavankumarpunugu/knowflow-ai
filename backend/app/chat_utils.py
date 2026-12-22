import re

_GREETING = re.compile(r"(hi|hello|hey|good morning|good afternoon|good evening|how are you|thanks|thank you)[.!?\s]*", re.IGNORECASE)
_FOLLOW_UP = re.compile(
    r"^(?:(?:and|also)\s+)?(?:what about|how about|why|how|explain|elaborate|give|show|provide|can you|could you|tell me more|what does that|what is that|what are those|why is that|how does that|does it|is it|are they|more on|continue|go on)\b",
    re.IGNORECASE,
)

def is_greeting_message(question: str) -> bool:
    """Return True for short conversational greetings that need no retrieval."""
    return bool(_GREETING.fullmatch(question.strip()))

def build_retrieval_query(question: str, history: list[dict] | None = None) -> str:
    """Add the last user turn only when a short follow-up depends on prior context."""
    previous_user = next((item.get("content", "").strip() for item in reversed(history or [])
                          if item.get("role") == "user" and item.get("content", "").strip()), "")
    if previous_user and _FOLLOW_UP.match(question.strip()):
        return f"{previous_user}\n{question}"
    return question
