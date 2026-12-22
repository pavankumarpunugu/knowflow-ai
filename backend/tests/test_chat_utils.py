from app.chat_utils import build_retrieval_query, is_greeting_message


def test_greetings_are_case_insensitive_and_allow_punctuation():
    assert is_greeting_message("Hi!")
    assert is_greeting_message("  GOOD MORNING  ")
    assert is_greeting_message("thanks.")
    assert not is_greeting_message("Tell me about Python")


def test_short_follow_up_reuses_previous_user_topic():
    history = [{"role": "user", "content": "Explain Python decorators"}]
    assert build_retrieval_query("give an example", history) == "Explain Python decorators\ngive an example"
    assert build_retrieval_query("What is AI?", history) == "What is AI?"


def test_standalone_question_is_not_changed():
    assert build_retrieval_query("What is database normalization?", []) == "What is database normalization?"
