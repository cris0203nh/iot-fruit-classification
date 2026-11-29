import os
from functools import lru_cache

from supabase import create_client


BUCKET = "agroscan-images"


def cloud_storage_enabled():
    return bool(
        os.getenv("AGROSCAN_SUPABASE_URL")
        and os.getenv("AGROSCAN_SUPABASE_SECRET_KEY")
    )


@lru_cache(maxsize=1)
def get_storage():
    if not cloud_storage_enabled():
        raise RuntimeError("Supabase Storage no configurado")

    client = create_client(
        os.environ["AGROSCAN_SUPABASE_URL"],
        os.environ["AGROSCAN_SUPABASE_SECRET_KEY"]
    )

    return client.storage.from_(BUCKET)


def upload_evidence(path, content, content_type):
    return get_storage().upload(
        path,
        content,
        file_options={
            "content-type": content_type,
            "upsert": "false"
        }
    )


def download_evidence(path):
    return get_storage().download(path)
