from uuid import uuid4
from fastapi import HTTPException
from app.core.config import settings
from app.services.profile_picture_storage import InvalidProfilePicture, ProfilePictureStorageError, profile_picture_storage


def validate_picture(payload):
    if payload.content_type not in {"image/jpeg", "image/png", "image/webp"}:
        raise HTTPException(status_code=415, detail="Use a JPEG, PNG, or WebP image.")
    if not 0 < payload.file_size <= settings.PROFILE_PICTURE_MAX_SIZE_BYTES:
        raise HTTPException(status_code=413, detail="Profile pictures must be 5 MB or smaller.")


async def create_profile_picture_upload(payload, current_user, role):
    validate_picture(payload)
    extension = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp"}[payload.content_type]
    object_key = f"profile-pictures/{role}/{current_user.id}/{uuid4().hex}.{extension}"
    try:
        upload_url = await profile_picture_storage.create_upload_url(
            object_key, payload.content_type, payload.file_size
        )
    except ProfilePictureStorageError as error:
        raise HTTPException(status_code=503, detail="Profile picture storage is unavailable.") from error
    return {"object_key": object_key, "upload_url": upload_url, "content_type": payload.content_type}


async def complete_profile_picture_upload(payload, current_user, db, role):
    validate_picture(payload)
    prefix = f"profile-pictures/{role}/{current_user.id}/"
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
