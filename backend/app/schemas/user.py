
import uuid
from datetime import datetime

from pydantic import EmailStr, Field, field_validator

from app.schemas.base import APIBaseSchema
from app.schemas.enums import UserRole


class UserCreate(APIBaseSchema):
    """
    Public registration schema.
    Users cannot choose their own role.
    Every public registration is assigned the resident role.
    """

    email: EmailStr
    password: str = Field(min_length=12, max_length=128)
    full_name: str = Field(min_length=2, max_length=150)

    @field_validator("password")
    @classmethod
    def validate_password_strength(cls, value: str) -> str:
        if not any(char.islower() for char in value):
            raise ValueError("Password must contain a lowercase letter.")

        if not any(char.isupper() for char in value):
            raise ValueError("Password must contain an uppercase letter.")

        if not any(char.isdigit() for char in value):
            raise ValueError("Password must contain a number.")

        if not any(not char.isalnum() for char in value):
            raise ValueError("Password must contain a special character.")

        return value

    @field_validator("full_name")
    @classmethod
    def validate_full_name(cls, value: str) -> str:
        value = value.strip()

        if not value:
            raise ValueError("Full name cannot be empty.")

        return value


class UserUpdate(APIBaseSchema):
    email: EmailStr | None = None
    full_name: str | None = Field(default=None, min_length=2, max_length=150)
    is_active: bool | None = None

    @field_validator("full_name")
    @classmethod
    def validate_full_name(cls, value: str | None) -> str | None:
        if value is not None:
            value = value.strip()

            if not value:
                raise ValueError("Full name cannot be empty.")

        return value


class UserResponse(APIBaseSchema):
    id: uuid.UUID
    email: EmailStr
    full_name: str
    role: UserRole
    is_active: bool
    last_login_at: datetime | None
    created_at: datetime
    updated_at: datetime
