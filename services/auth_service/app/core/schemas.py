from enum import Enum
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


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
    phone_number: str | None = None
    profile_picture: str | None = Field(default=None, validation_alias="profile_picture_url", serialization_alias="profile_picture")
    model_config = {"from_attributes": True}


class DeleteUser(BaseModel):
    username: str
    password: str


class BuyerOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    email: str
    username: str
    name: str
    shipping_address: str | None
    phone_number: str | None = None
    profile_picture: str | None = Field(default=None, validation_alias="profile_picture_url", serialization_alias="profile_picture")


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


class UserCountResponse(BaseModel):
    total_users: int


class CustomerStatisticsResponse(BaseModel):
    period: str
    new_customers: int


class DelegateRequest(BaseModel):
    user_id: UUID
    scopes: list[str] = Field(min_length=1)
