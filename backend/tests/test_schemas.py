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


def test_registration_requires_twelve_character_password_and_normalizes_email():
    from app.schemas import RegisterRequest

    with pytest.raises(ValidationError):
        RegisterRequest(email="person@example.com", password="short-pass")
    request = RegisterRequest(email=" Person@Example.com ", password="long-enough-password")
    assert str(request.email) == "person@example.com"


def test_registration_rejects_whitespace_only_and_control_character_passwords():
    from app.schemas import RegisterRequest

    with pytest.raises(ValidationError):
        RegisterRequest(email="person@example.com", password="            ")
    with pytest.raises(ValidationError):
        RegisterRequest(email="person@example.com", password="safe-password\nunsafe")
