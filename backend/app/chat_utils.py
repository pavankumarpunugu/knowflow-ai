import re

_GREETING = re.compile(r"(hi|hello|hey|good morning|good afternoon|good evening|how are you|thanks|thank you)[.!?\\s]*", re.IGNORECASE)

def is_greeting_message(question: str) -> bool:
    """Return True for short conversational greetings that need no retrieval."""
    return bool(_GREETING.fullmatch(question.strip()))

def build_retrieval_query(question: str, history: list[dict] | None = None) -> str:
    """Add the last user turn to short follow-ups so retrieval has a topic."""
    previous_user = next((item.get("content", "").strip() for item in reversed(history or [])
                          if item.get("role") == "user" and item.get("content", "").strip()), "")
    if previous_user and len(question.split()) <= 8:
        return f"{previous_user}\\n{question}"
    return question
