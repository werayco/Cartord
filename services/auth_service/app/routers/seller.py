from app.controllers import profile_picture_controller
from fastapi import APIRouter, Depends, status

from sqlalchemy.ext.asyncio import AsyncSession


from app.controllers.buyer_controller import BuyerController

from app.controllers.seller_controller import SellerController

from app.core.config import *

from app.core.schemas import *

from app.core.utils import cache_refresh_tokens, get_current_user_dep

from app.db.session import get_db

from app.models.seller import Seller

from app.services.mfa import confirm_enrollment, start_enrollment
from app.services.email_verification import request_verification, verify_email


seller_router = APIRouter(prefix="/api/v1/auth/seller", tags=["auth"])


@seller_router.patch("/update", response_model=SellerOut)
async def update_profile(
    payload: SellerProfileUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: Seller = Depends(get_current_user_dep(Seller)),
):
    return await SellerController.update_user(payload, db, current_user)


@seller_router.post("/register", status_code=status.HTTP_201_CREATED)
async def register(payload: RegisterSeller, db: AsyncSession = Depends(get_db)):

    return await SellerController.register_seller(payload, db)


@seller_router.delete("/{username}", status_code=status.HTTP_201_CREATED)
async def delete_user(
    username: str,
    db: AsyncSession = Depends(get_db),
    current_user: Seller = Depends(get_current_user_dep(Seller)),
):

    return await SellerController.delete_user(username, db, current_user)


@seller_router.get(
    "/sellers", status_code=status.HTTP_201_CREATED, response_model=list[SellerOut]
)
async def get_all_sellers(
    db: AsyncSession = Depends(get_db),
    current_user: Seller = Depends(get_current_user_dep(Seller)),
):

    return await SellerController.get_all_sellers(db, current_user)


@seller_router.post("/login")
async def login(payload: LoginRequest, db: AsyncSession = Depends(get_db)):

    return await SellerController.login(payload, db)


@seller_router.post("/login/mfa")
async def complete_mfa_login(
    payload: MFALoginRequest, db: AsyncSession = Depends(get_db)
):

    return await SellerController.complete_mfa_login(payload, db)


@seller_router.post("/mfa/enrollment")
async def begin_mfa_enrollment(
    payload: MFAEnrollmentRequest,
    current_user: Seller = Depends(get_current_user_dep(Seller)),
    db: AsyncSession = Depends(get_db),
):

    return await start_enrollment(current_user, "seller", payload.password, db)


@seller_router.post("/mfa/enrollment/verify")
async def verify_mfa_enrollment(
    payload: MFACodeRequest,
    current_user: Seller = Depends(get_current_user_dep(Seller)),
    db: AsyncSession = Depends(get_db),
):

    return await confirm_enrollment(current_user, "seller", payload.code, db)


@seller_router.post("/refresh")
async def refresh(
    payload: RefreshRequest,
    current_user: Seller = Depends(get_current_user_dep(Seller)),
):

    tokens = await cache_refresh_tokens(current_user, payload.refresh_token)

    return tokens


@seller_router.get("/me", response_model=SellerOut)
async def me(current_user: Seller = Depends(get_current_user_dep(Seller))):

    return current_user


@seller_router.post("/verification/request", status_code=status.HTTP_202_ACCEPTED)
async def request_seller_verification(
    current_user: Seller = Depends(get_current_user_dep(Seller)),
    db: AsyncSession = Depends(get_db),
):
    await request_verification(current_user, "seller", db)
    return {"message": "Verification email sent. Check your inbox and spam folder."}


@seller_router.get("/verification/confirm")
async def confirm_seller_verification(token: str, db: AsyncSession = Depends(get_db)):
    return await verify_email(token, {"seller": Seller}, db)


@seller_router.post("/change-password")
async def change_password(
    payload: ChangePasswordRequest,
    current_user=Depends(get_current_user_dep(Seller)),
    db: AsyncSession = Depends(get_db),
):

    return await BuyerController.change_password(payload, current_user, db)


@seller_router.post("/profile-picture/upload-url", response_model=ProfilePictureUploadResponse)
async def create_profile_picture_upload(payload: ProfilePictureUploadRequest, current_user: Seller = Depends(get_current_user_dep(Seller))):
    return await profile_picture_controller.create_profile_picture_upload(payload, current_user, "seller")


@seller_router.post("/profile-picture/complete", response_model=SellerOut)
async def complete_profile_picture_upload(payload: ProfilePictureCompleteRequest, current_user: Seller = Depends(get_current_user_dep(Seller)), db: AsyncSession = Depends(get_db)):
    return await profile_picture_controller.complete_profile_picture_upload(payload, current_user, db, "seller")
