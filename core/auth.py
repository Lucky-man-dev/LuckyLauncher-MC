import uuid
import hashlib


def offline_uuid(username: str) -> str:
    digest = hashlib.md5(f"OfflinePlayer:{username}".encode("utf-8")).digest()
    b = bytearray(digest)
    b[6] = (b[6] & 0x0F) | 0x30
    b[8] = (b[8] & 0x3F) | 0x80
    return str(uuid.UUID(bytes=bytes(b)))


def get_profile(username: str) -> dict:
    return {
        "name": username,
        "id": offline_uuid(username).replace("-", ""),
        "uuid": offline_uuid(username),
    }