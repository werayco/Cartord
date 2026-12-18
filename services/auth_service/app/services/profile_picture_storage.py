import asyncio
from urllib.parse import quote

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

from app.core.config import settings


class ProfilePictureStorageError(Exception):
    pass


class InvalidProfilePicture(Exception):
    pass


class ProfilePictureStorage:
    def __init__(self):
        self._client = None

    @property
    def bucket(self) -> str:
        return settings.PROFILE_PICTURE_S3_BUCKET or settings.MINIO_BUCKET

    def _storage_client(self):
        if settings.PROFILE_PICTURE_S3_BUCKET:
            return boto3.client(
                "s3",
                region_name=settings.PROFILE_PICTURE_S3_REGION,
                config=Config(signature_version="s3v4", s3={"addressing_style": "virtual"}),
            )

        if self._client is None:
            self._client = boto3.client(
                "s3",
                endpoint_url=settings.MINIO_ENDPOINT,
                aws_access_key_id=settings.MINIO_ACCESS_KEY,
                aws_secret_access_key=settings.MINIO_SECRET_KEY,
                region_name="us-east-1",
                config=Config(signature_version="s3v4", s3={"addressing_style": "path"}),
            )
        return self._client

    def _presigning_client(self):
        return boto3.client(
            "s3",
            endpoint_url=settings.MINIO_PRESIGN_ENDPOINT or settings.MINIO_ENDPOINT,
            aws_access_key_id=settings.MINIO_ACCESS_KEY,
            aws_secret_access_key=settings.MINIO_SECRET_KEY,
            region_name="us-east-1",
            config=Config(signature_version="s3v4", s3={"addressing_style": "path"}),
        )

    def public_url(self, object_key: str) -> str:
        if settings.PROFILE_PICTURE_S3_BUCKET:
            return (
                f"https://{self.bucket}.s3.{settings.PROFILE_PICTURE_S3_REGION}.amazonaws.com/"
                f"{quote(object_key, safe='/')}"
            )
        return f"{settings.MINIO_PUBLIC_ENDPOINT.rstrip('/')}/{self.bucket}/{quote(object_key, safe='/')}"

    async def create_upload_url(self, object_key: str, content_type: str, file_size: int) -> str:
        try:
            return await asyncio.to_thread(
                self._presigning_client().generate_presigned_url,
                "put_object",
                Params={
                    "Bucket": self.bucket,
                    "Key": object_key,
                    "ContentType": content_type,
                    "ContentLength": file_size,
                },
                ExpiresIn=settings.PROFILE_PICTURE_UPLOAD_TTL_SECONDS,
            )
        except (BotoCoreError, ClientError) as error:
            raise ProfilePictureStorageError from error

    async def verify(self, object_key: str, content_type: str, file_size: int) -> None:
        try:
            metadata = await asyncio.to_thread(
                self._storage_client().head_object,
                Bucket=self.bucket,
                Key=object_key,
            )
            if int(metadata.get("ContentLength", 0)) != file_size:
                raise InvalidProfilePicture("Uploaded file size does not match")
            if metadata.get("ContentType") != content_type:
                raise InvalidProfilePicture("Uploaded file content type does not match")
        except InvalidProfilePicture:
            raise
        except (BotoCoreError, ClientError) as error:
            raise ProfilePictureStorageError from error


profile_picture_storage = ProfilePictureStorage()
