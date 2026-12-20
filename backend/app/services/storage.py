"""Private object storage. Uploads wait at raw/{id}; inspected derivatives live at {id}."""
import asyncio
import io

from minio import Minio
from minio.error import S3Error

from app.core.config import get_settings


class Storage:
    def __init__(self) -> None:
        s = get_settings()
        self.bucket = s.MINIO_BUCKET
        self.client = Minio(
            s.MINIO_ENDPOINT, access_key=s.MINIO_ACCESS_KEY or None, secret_key=s.MINIO_SECRET_KEY or None, secure=False
        )

    async def ensure(self) -> None:
        def run() -> None:
            try:
                if not self.client.bucket_exists(self.bucket):
                    self.client.make_bucket(self.bucket)
            except S3Error as exc:
                if exc.code != "BucketAlreadyOwnedByYou":  # another process created it first
                    raise

        await asyncio.to_thread(run)

    async def ready(self) -> bool:
        return await asyncio.to_thread(self.client.bucket_exists, self.bucket)

    async def put(self, key: str, body: bytes, mime: str) -> None:
        await asyncio.to_thread(self.client.put_object, self.bucket, key, io.BytesIO(body), len(body), mime)

    async def get(self, key: str) -> bytes:
        def run() -> bytes:
            res = self.client.get_object(self.bucket, key)
            try:
                return res.read()
            finally:
                res.close()
                res.release_conn()

        return await asyncio.to_thread(run)

    async def delete(self, key: str) -> None:
        await asyncio.to_thread(self.client.remove_object, self.bucket, key)


storage = Storage()
