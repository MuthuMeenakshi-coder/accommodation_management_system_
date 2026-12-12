
from pydantic import EmailStr, Field

from app.schemas.base import APIBaseSchema


class LoginRequest(APIBaseSchema):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class TokenResponse(APIBaseSchema):
    access_token: str
    token_type: str = "bearer"
    expires_in: int = Field(gt=0)


class AuthResponse(APIBaseSchema):
    access_token: str
    token_type: str = "bearer"
    expires_in: int = Field(gt=0)
    user: "UserResponse"


from app.schemas.user import UserResponse

AuthResponse.model_rebuild()
