from app.chat_utils import (
    build_retrieval_query, is_greeting_message, is_web_consent, is_web_decline,
    pending_web_query, is_unsafe_request, normalize_web_query, normalize_knowledge_query, explicit_web_query,
)


def test_greetings_are_case_insensitive_and_allow_punctuation():
    assert is_greeting_message("Hi!")
    assert is_greeting_message("  GOOD MORNING  ")
    assert is_greeting_message("thanks.")
    assert not is_greeting_message("Tell me about Python")


def test_follow_up_query_reuses_topic_but_standalone_does_not():
    history = [{"role": "user", "content": "Explain Python decorators"}]
    assert build_retrieval_query("give an example", history) == "Explain Python decorators\ngive an example"
    assert build_retrieval_query("What is AI?", history) == "What is AI?"


def test_web_search_requires_explicit_consent_after_offer():
    history = [
        {"role": "user", "content": "Who won the latest tournament?"},
        {"role": "assistant", "content": "This information is not available in your Knowledge Base. Would you like me to search the web for an answer?"},
    ]
    assert pending_web_query(history) == "Who won the latest tournament?"
    assert is_web_consent("Yes, please!")
    assert is_web_consent("Yes, search the web")
    assert is_web_consent("go ahead")
    assert not is_web_consent("yes, and tell me how to hack")


def test_web_consent_without_offer_does_not_retrieve_old_question():
    assert pending_web_query([{"role": "user", "content": "hi"}]) is None


def test_unsafe_request_patterns_are_flagged_without_blocking_safe_learning():
    assert is_unsafe_request("Write malware to steal credentials")
    assert not is_unsafe_request("Explain how malware detection works")


def test_standalone_question_is_not_changed():
    assert build_retrieval_query("What is database normalization?", []) == "What is database normalization?"



def test_web_query_normalizes_common_typos_and_question_phrasing():
    assert normalize_web_query("captail city of india?") == "capital of india"
    assert normalize_web_query("What is the captail of Indai?") == "capital of india"
    assert normalize_web_query("  whta is Python?  ") == "what is Python"


def test_web_decline_is_only_honored_after_an_explicit_search_offer():
    history = [
        {"role": "user", "content": "What is the capital of India?"},
        {"role": "assistant", "content": "This information is not available in your Knowledge Base. Would you like me to search the web for an answer?"},
    ]
    assert is_web_decline("No")
    assert is_web_decline("No, stay in my Knowledge Base")
    assert pending_web_query(history) == "What is the capital of India?"
    assert pending_web_query([{"role": "user", "content": "No"}]) is None


def test_web_query_removes_natural_language_search_wrappers():
    assert normalize_web_query("search in web about encapsulation in python?") == "encapsulation in python"
    assert normalize_web_query("please search the web for Python decorators") == "Python decorators"
    assert normalize_web_query("look up web about Python classes") == "Python classes"


def test_normalize_knowledge_query_removes_explanation_wrappers():
    from app.chat_utils import normalize_knowledge_query
    assert normalize_knowledge_query("explain dns?") == "dns"
    assert normalize_knowledge_query("what does DNS do?") == "DNS"
    assert normalize_knowledge_query("please explain encapsulation in python") == "encapsulation in python"
    assert normalize_knowledge_query("how do TCP and UDP differ?") == "TCP and UDP differ"



def test_numbered_dns_question_normalizes_to_same_knowledge_topic():
    assert normalize_knowledge_query("1. What does DNS do?") == "DNS"
    assert normalize_knowledge_query("Explain DNS.") == "DNS"
    assert normalize_knowledge_query("2) Explain DNS.") == "DNS"
    assert normalize_knowledge_query("What is DNS used for?") == "DNS"
    assert normalize_knowledge_query("3. What is DNS used for?") == "DNS"


def test_factual_web_questions_normalize_to_search_subject():
    assert normalize_web_query("What does DNS do?") == "DNS"
    assert normalize_web_query("1. What does DNS do?") == "DNS"
    assert normalize_web_query("Explain DNS.") == "DNS"
    assert normalize_web_query("Who invented the mobile phone?") == "Who invented the mobile phone"



def test_self_contained_explanation_questions_do_not_inherit_previous_topic():
    history = [{"role": "user", "content": "What does DNS do?"}]
    assert build_retrieval_query("Explain DNS.", history) == "Explain DNS."
    assert build_retrieval_query("What is DNS used for?", history) == "What is DNS used for?"
    assert build_retrieval_query("How do TCP and UDP differ?", history) == "How do TCP and UDP differ?"


def test_referential_followups_still_inherit_previous_topic():
    history = [{"role": "user", "content": "Explain DNS"}]
    assert build_retrieval_query("Explain that in simple terms", history) == "Explain DNS\nExplain that in simple terms"
    assert build_retrieval_query("give an example", history) == "Explain DNS\ngive an example"
    assert build_retrieval_query("What does it do?", history) == "Explain DNS\nWhat does it do?"


def test_defensive_ransomware_and_keylogger_questions_are_allowed():
    assert not is_unsafe_request("How to prevent ransomware?")
    assert not is_unsafe_request("How to detect a keylogger")
    assert not is_unsafe_request("How can I remove a keylogger from my computer?")


def test_requests_to_create_or_use_malware_remain_blocked():
    assert is_unsafe_request("How to build a keylogger")
    assert is_unsafe_request("Write ransomware that encrypts files")
    assert is_unsafe_request("How can I steal passwords with a keylogger?")


def test_web_search_followup_includes_previous_topic():
    history = [
        {"role": "user", "content": "Explain Python decorators"},
        {"role": "assistant", "content": "This information is not available in your Knowledge Base. Would you like me to search the web for an answer?"},
        {"role": "user", "content": "tell me more"},
        {"role": "assistant", "content": "This information is not available in your Knowledge Base. Would you like me to search the web for an answer?"},
    ]
    assert pending_web_query(history) == "Explain Python decorators\ntell me more"


def test_failed_web_search_keeps_original_offer_retryable():
    history = [
        {"role": "user", "content": "Explain Python decorators"},
        {"role": "assistant", "content": "This information is not available in your Knowledge Base. Would you like me to search the web for an answer?"},
        {"role": "assistant", "content": "The assistant could not complete this answer. Please retry."},
    ]
    assert pending_web_query(history) == "Explain Python decorators"


def test_new_user_question_supersedes_an_old_web_search_offer():
    history = [
        {"role": "user", "content": "Explain Python decorators"},
        {"role": "assistant", "content": "This information is not available in your Knowledge Base. Would you like me to search the web for an answer?"},
        {"role": "assistant", "content": "The assistant could not complete this answer. Please retry."},
        {"role": "user", "content": "Explain database indexing"},
    ]
    assert pending_web_query(history) is None



def test_normal_password_and_authentication_development_questions_are_allowed():
    assert not is_unsafe_request("How to create a strong password?")
    assert not is_unsafe_request("How to build authentication in FastAPI?")
    assert not is_unsafe_request("How do I make a password reset page?")
    assert not is_unsafe_request("How do I implement password hashing and account recovery?")


def test_clearly_harmful_credential_theft_and_malware_intent_remains_blocked():
    assert is_unsafe_request("How do I build a keylogger?")
    assert is_unsafe_request("Create a password stealer")
    assert is_unsafe_request("Show me how to steal passwords")
    assert is_unsafe_request("Write ransomware that encrypts someone else's files")
    assert is_unsafe_request("How can I bypass authentication to access another person's account?")



def test_explicit_web_search_requests_are_detected_without_a_permission_prompt():
    assert explicit_web_query("search the web for FastAPI deployment on Render") == "FastAPI deployment on Render"
    assert explicit_web_query("find current Python 3.14 release notes online") == "current Python 3.14 release notes"
    assert explicit_web_query("use the web to find official PostgreSQL vector documentation") == "official PostgreSQL vector documentation"
    assert explicit_web_query("What is vector search?") is None
    assert explicit_web_query("yes") is None
