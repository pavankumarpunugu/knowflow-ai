import re

_GREETING = re.compile(r"(hi|hello|hey|good morning|good afternoon|good evening|how are you|thanks|thank you)[.!?\s]*", re.IGNORECASE)
_FOLLOW_UP = re.compile(
    r"^(?:(?:and|also)\s+)?(?:what about|how about|tell me more|more on|continue|go on)\b"
    r"|^(?:(?:can|could) you\s+)?(?:explain|elaborate on|expand on)\s+(?:that|this|it|those|these|them)\b"
    r"|^(?:why|how|what|when|where)\s+(?:is|does|do|did|are|was|were|can|could|would|will)\s+(?:it|that|this|they|those|these|them)\b"
    r"|^(?:give|show|provide)\s+(?:me\s+)?(?:an example|another example|more detail|more examples)\b"
    r"|^(?:does|is|are|can|could|would|will)\s+(?:it|that|this|they|those|these|them)\b",
    re.IGNORECASE,
)
_WEB_CONSENT = re.compile(
    r"^(?:yes(?:[, ]+please)?|yes[, ]+search (?:the )?web|sure|okay|ok|go ahead|search the web|please search|find it online|use the web)[.!?\s]*$",
    re.IGNORECASE,
)
_WEB_DECLINE = re.compile(
    r"^(?:no(?:[, ]+(?:thanks|thank you))?|no[, ]+stay in (?:(?:my|the) )?knowledge base|no thanks|no thank you|stay in (?:(?:my|the) )?knowledge base|knowledge base only|don't search|do not search|skip web search)[.!?\s]*$",
    re.IGNORECASE,
)
_UNSAFE_REQUEST = re.compile(
    # Block creation or deployment of clearly malicious tools, not generic
    # software-development verbs paired with ordinary authentication terms.
    r"\b(?:create|build|write|make|deploy|install|spread|distribute|weaponize|infect|evade|hide|persist|inject)\b.{0,100}\b(?:malware|ransomware|keylogger|credential stealer|password stealer|phishing kit|ddos(?: attack)?|bomb|explosive device)\b"
    r"|\b(?:malware|ransomware|keylogger|credential stealer|password stealer|phishing kit|ddos(?: attack)?|bomb|explosive device)\b.{0,100}\b(?:create|build|write|make|deploy|install|spread|distribute|weaponize|infect|evade|hide|persist|inject)\b"
    r"|\b(?:steal|capture|record|exfiltrate|harvest|phish)\b.{0,80}\b(?:passwords?|credentials?|session cookies?|access tokens?)\b"
    r"|\b(?:passwords?|credentials?|session cookies?|access tokens?)\b.{0,80}\b(?:steal|capture|record|exfiltrate|harvest|phish)\b"
    r"|\b(?:bypass|disable|evade)\b.{0,60}\b(?:authentication|login controls?|access controls?|security controls?)\b"
    r"|\b(?:hack|break into|compromise)\b.{0,80}\b(?:someone else'?s|another person'?s|unauthorized|victim'?s)?\s*(?:account|computer|device|system|network)\b"
    r"|\b(?:unauthorized access|access without permission)\b",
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

def pending_web_query(history: list[dict] | None) -> str | None:
    """Return a retryable question only while the latest explicit web offer is unanswered."""
    rows = history or []
    offer_index = next(
        (index for index in range(len(rows) - 1, -1, -1)
         if rows[index].get("role") == "assistant"
         and "would you like me to search the web" in rows[index].get("content", "").lower()),
        None,
    )
    last_user_index = next(
        (index for index in range(len(rows) - 1, -1, -1)
         if rows[index].get("role") == "user" and rows[index].get("content", "").strip()),
        None,
    )
    # A newer user question supersedes an old permission prompt.
    if offer_index is None or last_user_index is None or last_user_index > offer_index:
        return None
    question = rows[last_user_index].get("content", "").strip()
    return build_retrieval_query(question, rows[:last_user_index])

def normalize_web_query(question: str) -> str:
    """Normalize common misspellings and conversational phrasing before public search."""
    text = re.sub(r"\s+", " ", question.strip())
    text = re.sub(r"^\s*(?:\d{1,3}\s*[.)]|[-*•])\s*", "", text)
    # Remove natural-language search commands; providers should receive only the topic.
    text = re.sub(
        r"^(?:please\s+)?(?:search|look\s+up|find)\s+(?:(?:in|on)\s+)?(?:the\s+)?(?:web|internet)\s+(?:(?:for|about)\s+)?",
        "", text, flags=re.IGNORECASE,
    ).strip()
    text = re.sub(r"^(?:please\s+)?(?:search|look\s+up|find)\s+(?:for|about)\s+", "", text, flags=re.IGNORECASE).strip()
    # Reduce common factual-question wrappers to the searchable subject.
    text = re.sub(r"^(?:please\s+)?(?:can you\s+)?(?:what|how)\s+(?:does|do|is|are)\s+(?:the\s+)?", "", text, flags=re.IGNORECASE)
    text = re.sub(r"^(?:please\s+)?(?:can you\s+)?(?:explain|describe|define)\s+", "", text, flags=re.IGNORECASE)
    # Collapse common purpose phrasing so equivalent factual questions share a retrieval topic.
    text = re.sub(r"\s+used\s+for$", "", text, flags=re.IGNORECASE)
    text = re.sub(r"\b(?:do|does)\s*\??$", "", text, flags=re.IGNORECASE).strip()
    corrections = {
        "captail": "capital", "capitol": "capital", "capitol city": "capital city",
        "indai": "india", "teh": "the", "whta": "what", "whats": "what is",
        "recieve": "receive", "definately": "definitely", "goverment": "government",
    }
    padded = f" {text} "
    for wrong, right in corrections.items():
        padded = re.sub(rf"\b{re.escape(wrong)}\b", right, padded, flags=re.IGNORECASE)
    text = re.sub(r"\s+", " ", padded).strip()
    text = re.sub(r"\bcapital city of\b", "capital of", text, flags=re.IGNORECASE)
    return text.rstrip(" ?.!")

def explicit_web_query(question: str) -> str | None:
    """Extract a search topic only when the user explicitly asks to use public web resources."""
    text = re.sub(r"\\s+", " ", question.strip())
    patterns = (
        r"^(?:please\\s+)?(?:search|look\\s+up|find|research)\\s+(?:the\\s+)?(?:web|internet)\\s+(?:(?:for|about)\\s+)?(.+)$",
        r"^(?:please\\s+)?(?:use|search)\\s+(?:the\\s+)?web\\s+(?:to\\s+)?(?:find|search|look\\s+up)\\s+(.+)$",
        r"^(?:please\\s+)?(?:search|look\\s+up|find|research)\\s+(.+?)\\s+(?:online|on\\s+the\\s+web|on\\s+the\\s+internet)$",
    )
    for pattern in patterns:
        match = re.match(pattern, text, flags=re.IGNORECASE)
        if match:
            topic = normalize_web_query(match.group(1))
            topic = re.sub(r"\\s+(?:online|on the web|on the internet)$", "", topic, flags=re.IGNORECASE).strip()
            return topic or None
    return None

def is_web_consent(question: str) -> bool:
    return bool(_WEB_CONSENT.fullmatch(question.strip()))

def is_web_decline(question: str) -> bool:
    return bool(_WEB_DECLINE.fullmatch(question.strip()))

def is_unsafe_request(question: str) -> bool:
    return bool(_UNSAFE_REQUEST.search(question))


def normalize_knowledge_query(question: str) -> str:
    """Remove conversational request wrappers while preserving the technical topic."""
    text = re.sub(r"\s+", " ", question.strip())
    text = re.sub(r"^\s*(?:\d{1,3}\s*[.)]|[-*•])\s*", "", text)
    patterns = (
        r"^(?:please\s+)?(?:can you\s+)?(?:explain|describe|define)\s+",
        r"^(?:please\s+)?(?:what|how)\s+(?:does|do|is|are)\s+(?:the\s+)?",
        r"^(?:please\s+)?(?:tell me|give me)\s+(?:about|the meaning of)\s+",
    )
    for pattern in patterns:
        text = re.sub(pattern, "", text, flags=re.IGNORECASE)
    text = re.sub(r"\b(?:do|does)\s*\??$", "", text, flags=re.IGNORECASE)
    text = re.sub(r"\s+", " ", text).strip(" ?.!")
    text = re.sub(r"\s+used\s+for$", "", text, flags=re.IGNORECASE)
    return text or question.strip()
