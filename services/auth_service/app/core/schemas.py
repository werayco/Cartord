from enum import Enum
from typing import Literal
from uuid import UUID
from decimal import Decimal
from pydantic import BaseModel, ConfigDict, Field, field_validator

class RegisterRequest(BaseModel):
    email: str
    name: str
    username: str
    password: str
    shipping_address: str


class LoginRequest(BaseModel):
    username: str
    password: str


class MFAEnrollmentRequest(BaseModel):
    password: str


class MFACodeRequest(BaseModel):
    code: str = Field(pattern=r"^[0-9]{6}$")


class MFALoginRequest(MFACodeRequest):
    challenge_token: str


class ChangePasswordRequest(BaseModel):
    old_password: str
    new_password: str


class PasswordResetRequest(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    role: Literal["buyer", "seller"] = "buyer"


class PasswordResetConfirm(BaseModel):
    token: str = Field(min_length=1, max_length=4096)
    new_password: str = Field(min_length=8, max_length=72)

    @field_validator("new_password")
    @classmethod
    def validate_password_bytes(cls, value):
        if len(value.encode("utf-8")) > 72:
            raise ValueError("Password must be at most 72 UTF-8 bytes")
        return value


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str


class RefreshRequest(BaseModel):
    refresh_token: str


class AccessTokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class Roles(Enum):
    ADMIN = "admin"
    SELLER = "seller"


class RegisterSeller(BaseModel):
    email: str
    name: str
    password: str
    username: str


class RegisterAdmin(BaseModel):
    email: str
    name: str
    password: str
    username: str


class SellerOut(BaseModel):
    id: UUID
    email: str
    name: str
    username: str
    role: str
    is_verified: bool = False
    phone_number: str | None = None
    profile_picture: str | None = Field(
        default=None,
        validation_alias="profile_picture_url",
        serialization_alias="profile_picture",
    )

    model_config = {"from_attributes": True}


class DeleteUser(BaseModel):
    username: str
    password: str


class BuyerOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    email: str
    username: str
    name: str
    is_verified: bool = False
    shipping_address: str | None
    phone_number: str | None = None
    profile_picture: str | None = Field(
        default=None,
        validation_alias="profile_picture_url",
        serialization_alias="profile_picture",
    )


class ProfileUpdateRequest(BaseModel):
    name: str | None = None
    email: str | None = None
    username: str | None = None

    shipping_address: str | None = None

    phone_number: str | None = None

    profile_picture_url: str | None = None

    id: UUID


class UpdateUser(BaseModel):
    email: str | None = None

    name: str | None = None

    username: str | None = None

    shipping_address: str | None = None

    phone_number: str | None = None

    profile_picture_url: str | None = None


class SellerProfileUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: str | None = Field(default=None, min_length=1, max_length=200)
    email: str | None = Field(default=None, max_length=254, pattern=r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
    phone_number: str | None = Field(default=None, max_length=32)

    @field_validator("name", "email")
    @classmethod
    def reject_null(cls, value):
        if value is None:
            raise ValueError("This field cannot be null")
        return value


class ProfilePictureUploadRequest(BaseModel):
    content_type: str
    file_size: int = Field(gt=0)


class ProfilePictureUploadResponse(BaseModel):
    object_key: str
    upload_url: str
    content_type: str


class ProfilePictureCompleteRequest(BaseModel):
    object_key: str
    content_type: str
    file_size: int = Field(gt=0)


class LLMApiKeyRequest(BaseModel):
    provider: str = Field(default="groq", pattern="^groq$")
    api_key: str = Field(min_length=1, max_length=512)


class UserCountResponse(BaseModel):
    total_users: int


class CustomerStatisticsResponse(BaseModel):
    period: str

    new_customers: int


class DelegateRequest(BaseModel):
    user_id: UUID
    scopes: list[str] = Field(min_length=1)


class Start(BaseModel):
    recipient: str = Field(min_length=1, max_length=255)
    amount: Decimal = Field(gt=0, le=1000000, decimal_places=2)

class Confirm(BaseModel):
    otp: str = Field(pattern=r"^[0-9]{6}$")
