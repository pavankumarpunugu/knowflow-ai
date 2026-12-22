from datetime import datetime
from pydantic import BaseModel, EmailStr, Field, field_validator

class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=10, max_length=128)

class LoginRequest(BaseModel):
    email: EmailStr
    password: str

class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"

class UserResponse(BaseModel):
    id: int
    email: EmailStr

class DocumentResponse(BaseModel):
    id: int
    filename: str
    status: str
    chunk_count: int
    created_at: datetime

class AskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    conversation_id: int | None = Field(default=None, ge=1)
    web_search_consent: bool = False
    web_search_declined: bool = False

    @field_validator("question")
    @classmethod
    def normalize_question(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Question cannot be blank.")
        if any(ord(char) < 32 and char not in "\n\t" for char in cleaned):
            raise ValueError("Question contains unsupported control characters.")
        return cleaned

class ConversationCreate(BaseModel):
    title: str = Field(default="New chat", min_length=1, max_length=160)

class ConversationRename(BaseModel):
    title: str = Field(min_length=1, max_length=160)
