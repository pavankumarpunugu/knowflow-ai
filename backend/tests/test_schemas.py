import pytest
from pydantic import ValidationError
from app.schemas import AskRequest, ConversationCreate, ConversationRename, LoginRequest


def test_web_search_consent_and_decline_cannot_both_be_true():
    with pytest.raises(ValidationError, match="not both"):
        AskRequest(
            question="What is DNS?",
            web_search_consent=True,
            web_search_declined=True,
        )


def test_login_password_has_a_bounded_length():
    with pytest.raises(ValidationError):
        LoginRequest(email="person@example.com", password="x" * 129)


def test_conversation_titles_are_trimmed_and_blank_rename_is_rejected():
    assert ConversationCreate(title="  Project notes  ").title == "Project notes"
    assert ConversationCreate(title="   ").title == "New chat"
    assert ConversationRename(title="  Research  ").title == "Research"
    with pytest.raises(ValidationError, match="cannot be blank"):
        ConversationRename(title="   ")
