import secrets

from app.db.redis_client import redis_client

OTP_TTL_SECONDS = 10 * 60


async def generate_transfer_otp(transfer_id: str) -> str:
    otp = f"{secrets.randbelow(1_000_000):06d}"
    await redis_client.set(f"transfer:otp:{transfer_id}", otp, ex=OTP_TTL_SECONDS)
    return otp


async def verify_transfer_otp(transfer_id: str, otp: str) -> bool:
    expected = await redis_client.get(f"transfer:otp:{transfer_id}")
    return expected is not None and secrets.compare_digest(str(expected), str(otp))
