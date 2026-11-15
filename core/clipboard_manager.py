"""Внутренний буфер обмена для инстансов (сборок)."""


class InstanceClipboard:
    _copied_id: str | None = None

    @classmethod
    def copy(cls, instance_name: str):
        cls._copied_id = instance_name

    @classmethod
    def peek(cls) -> str | None:
        return cls._copied_id

    @classmethod
    def take(cls) -> str | None:
        return cls._copied_id

    @classmethod
    def clear(cls):
        cls._copied_id = None

    @classmethod
    def has_content(cls) -> bool:
        return bool(cls._copied_id)