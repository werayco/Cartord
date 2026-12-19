from fastapi import APIRouter, Depends, status, Body, Query, HTTPException
from uuid import uuid4

from sqlalchemy import or_, select

from sqlalchemy.ext.asyncio import AsyncSession


from app.controllers.buyer_controller import BuyerController

from app.core.schemas import (
    BuyerOut,
    ChangePasswordRequest,
    DeleteUser,
    LoginRequest,
    MFAEnrollmentRequest,
    MFACodeRequest,
    MFALoginRequest,
    RefreshRequest,
    RegisterRequest,
    UpdateUser,
    ProfileUpdateRequest,
    ProfilePictureUploadRequest,
    ProfilePictureUploadResponse,
    ProfilePictureCompleteRequest,
    LLMApiKeyRequest,
)

from app.core.utils import cache_refresh_tokens, get_current_user_dep

from app.db.session import get_db

from app.models.buyer import Buyer

from app.services.mfa import confirm_enrollment, start_enrollment
from app.services.profile_picture_storage import (
    InvalidProfilePicture,
    ProfilePictureStorageError,
    profile_picture_storage,
)
from app.core.config import settings
from app.core.utils import _fernet
from app.models.llm_api_key import LLMApiKey
from app.services.email_verification import request_verification, verify_email


buyer_router = APIRouter(prefix="/api/v1/auth/buyer", tags=["auth"])


@buyer_router.get("/recipient")
async def find_recipient(
    query: str = Query(..., min_length=1),
    current_user: Buyer = Depends(get_current_user_dep(Buyer)),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Buyer).where(
            Buyer.id != current_user.id,
            or_(Buyer.username == query, Buyer.email == query),
        )
    )
    buyer = result.scalar_one_or_none()
    if buyer is None:
        raise HTTPException(status_code=404, detail="Recipient does not exist")
    return {"id": str(buyer.id), "name": buyer.name, "username": buyer.username, "email": buyer.email}


def _fernet() -> Fernet:
    if not settings.LLM_API_KEY_ENCRYPTION_KEY:
        raise HTTPException(status_code=503, detail="LLM key storage is not configured")
    try:
        return Fernet(settings.LLM_API_KEY_ENCRYPTION_KEY.encode())
    except Exception as error:
        raise HTTPException(status_code=503, detail="LLM key storage is misconfigured") from error


@buyer_router.put("/profile/llm-api-key")
async def save_llm_api_key(
    payload: LLMApiKeyRequest,
    current_user: Buyer = Depends(get_current_user_dep(Buyer)),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(LLMApiKey).where(LLMApiKey.user_id == current_user.id))
    record = result.scalar_one_or_none()
    encrypted = _fernet().encrypt(payload.api_key.encode()).decode()
    if record is None:
        record = LLMApiKey(user_id=current_user.id, provider=payload.provider, encrypted_api_key=encrypted)
        db.add(record)
    else:
        record.provider = payload.provider
        record.encrypted_api_key = encrypted
    await db.commit()
    return {"provider": payload.provider, "configured": True}


@buyer_router.get("/profile/llm-api-key")
async def llm_api_key_status(
    current_user: Buyer = Depends(get_current_user_dep(Buyer)),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(LLMApiKey).where(LLMApiKey.user_id == current_user.id))
    record = result.scalar_one_or_none()
    return {"provider": record.provider if record else "groq", "configured": record is not None}


@buyer_router.delete("/profile/llm-api-key")
async def delete_llm_api_key(
    current_user: Buyer = Depends(get_current_user_dep(Buyer)),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(LLMApiKey).where(LLMApiKey.user_id == current_user.id))
    record = result.scalar_one_or_none()
    if record:
        await db.delete(record)
        await db.commit()
    return {"configured": False}


@buyer_router.post("/register", status_code=status.HTTP_201_CREATED)
async def register(payload: RegisterRequest, db: AsyncSession = Depends(get_db)):

    return await BuyerController.register(payload, db)


@buyer_router.post("/login")
async def login(payload: LoginRequest, db: AsyncSession = Depends(get_db)):

    return await BuyerController.login(payload, db)


@buyer_router.post("/login/mfa")
async def complete_mfa_login(
    payload: MFALoginRequest, db: AsyncSession = Depends(get_db)
):

    return await BuyerController.complete_mfa_login(payload, db)


@buyer_router.post("/mfa/enrollment")
async def begin_mfa_enrollment(
    payload: MFAEnrollmentRequest,
    current_user: Buyer = Depends(get_current_user_dep(Buyer)),
    db: AsyncSession = Depends(get_db),
):

    return await start_enrollment(current_user, "buyer", payload.password, db)


@buyer_router.post("/mfa/enrollment/verify")
async def verify_mfa_enrollment(
    payload: MFACodeRequest,
    current_user: Buyer = Depends(get_current_user_dep(Buyer)),
    db: AsyncSession = Depends(get_db),
):

    return await confirm_enrollment(current_user, "buyer", payload.code, db)


@buyer_router.post("/refresh")
async def refresh(
    payload: RefreshRequest, current_user: Buyer = Depends(get_current_user_dep(Buyer))
):

    tokens = await cache_refresh_tokens(
        current_user.id, payload.refresh_token, current_user
    )

    return tokens


@buyer_router.get("/me", response_model=BuyerOut)
async def me(current_user: Buyer = Depends(get_current_user_dep(Buyer))):

    return current_user


@buyer_router.post("/verification/request", status_code=status.HTTP_202_ACCEPTED)
async def request_buyer_verification(
    current_user: Buyer = Depends(get_current_user_dep(Buyer)),
    db: AsyncSession = Depends(get_db),
):
    await request_verification(current_user, "buyer", db)
    return {"message": "Verification email sent. Check your inbox and spam folder."}


@buyer_router.get("/verification/confirm")
async def confirm_buyer_verification(token: str, db: AsyncSession = Depends(get_db)):
    return await verify_email(token, {"buyer": Buyer}, db)


@buyer_router.get("/search")
async def search_buyers(
    name: str = Query(..., min_length=1),
    limit: int = Query(5, ge=1, le=20),
    current_user: Buyer = Depends(get_current_user_dep(Buyer)),
    db: AsyncSession = Depends(get_db),
):
    """Find transfer recipients by name, username, or email."""

    pattern = f"%{name.strip()}%"

    result = await db.execute(
        select(Buyer)
        .where(
            or_(
                Buyer.name.ilike(pattern),
                Buyer.username.ilike(pattern),
                Buyer.email.ilike(pattern),
            )
        )
        .limit(limit)
    )

    return {
        "users": [
            {
                "id": str(buyer.id),
                "full_name": buyer.name,
                "username": buyer.username,
                "email": buyer.email,
            }
            for buyer in result.scalars().all()
        ]
    }


@buyer_router.post("/change-password")
async def change_password(
    payload: ChangePasswordRequest,
    current_user: Buyer = Depends(get_current_user_dep(Buyer)),
    db: AsyncSession = Depends(get_db),
):

    return await BuyerController.change_password(payload, current_user, db)


@buyer_router.patch("/update")
async def update_user(
    payload: dict = Body(...),
    current_user: Buyer = Depends(get_current_user_dep(Buyer)),
    db: AsyncSession = Depends(get_db),
):

    return await BuyerController.update_user(payload, db, current_user)


@buyer_router.post("/profile-picture/upload-url", response_model=ProfilePictureUploadResponse)
async def create_profile_picture_upload(
    payload: ProfilePictureUploadRequest,
    current_user: Buyer = Depends(get_current_user_dep(Buyer)),
):
    if payload.content_type not in {"image/jpeg", "image/png", "image/webp"}:
        raise HTTPException(status_code=415, detail="Use a JPEG, PNG, or WebP image.")
    if payload.file_size > settings.PROFILE_PICTURE_MAX_SIZE_BYTES:
        raise HTTPException(status_code=413, detail="Profile pictures must be 5 MB or smaller.")

    extension = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp"}[payload.content_type]
    object_key = f"profile-pictures/{current_user.id}/{uuid4().hex}.{extension}"
    try:
        upload_url = await profile_picture_storage.create_upload_url(
            object_key, payload.content_type, payload.file_size
        )
    except ProfilePictureStorageError as error:
        raise HTTPException(status_code=503, detail="Profile picture storage is unavailable.") from error
    return {"object_key": object_key, "upload_url": upload_url, "content_type": payload.content_type}


@buyer_router.post("/profile-picture/complete", response_model=BuyerOut)
async def complete_profile_picture_upload(
    payload: ProfilePictureCompleteRequest,
    current_user: Buyer = Depends(get_current_user_dep(Buyer)),
    db: AsyncSession = Depends(get_db),
):
    prefix = f"profile-pictures/{current_user.id}/"
    if not payload.object_key.startswith(prefix):
        raise HTTPException(status_code=400, detail="Invalid profile picture key.")
    try:
        await profile_picture_storage.verify(
            payload.object_key, payload.content_type, payload.file_size
        )
    except InvalidProfilePicture as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    except ProfilePictureStorageError as error:
        raise HTTPException(status_code=503, detail="Profile picture storage is unavailable.") from error

    current_user.profile_picture_url = profile_picture_storage.public_url(payload.object_key)
    await db.commit()
    await db.refresh(current_user)
    return current_user


@buyer_router.delete("/delete")
async def delete_user(
    payload: DeleteUser,
    current_user: Buyer = Depends(get_current_user_dep(Buyer)),
    db: AsyncSession = Depends(get_db),
):

    return await BuyerController.delete_user(payload, db, current_user)
