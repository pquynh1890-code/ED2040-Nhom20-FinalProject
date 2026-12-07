from __future__ import annotations

from typing import Protocol, TypedDict


class SuggestedQuestion(TypedDict):
    question: str
    answer: str
    difficulty: str
    explanation: str


class KnowledgeAIProvider(Protocol):
    name: str

    def summarize_material(self, file_data: bytes, mime_type: str) -> str: ...

    def suggest_questions(
        self, file_data: bytes, mime_type: str
    ) -> list[SuggestedQuestion]: ...


class AIProviderNotConfigured(RuntimeError):
    pass


_provider: KnowledgeAIProvider | None = None


def configure_provider(provider: KnowledgeAIProvider | None) -> None:
    """Register an explicitly supplied provider; no provider is loaded implicitly."""
    global _provider
    _provider = provider


def get_ai_status() -> dict[str, str | bool]:
    if _provider is None:
        return {
            "configured": False,
            "provider": "",
            "message": (
                "AI học liệu chưa được cấu hình. Nội dung tài liệu không được gửi "
                "đến dịch vụ bên ngoài. Khi tích hợp, tóm tắt và câu hỏi đề xuất "
                "phải được giáo viên duyệt trước khi sử dụng."
            ),
        }
    return {
        "configured": True,
        "provider": _provider.name,
        "message": (
            f"Nhà cung cấp AI đã cấu hình: {_provider.name}. "
            "Câu hỏi đề xuất vẫn cần giáo viên duyệt."
        ),
    }


def summarize_material(file_data: bytes, mime_type: str) -> str:
    if _provider is None:
        raise AIProviderNotConfigured("Knowledge Store AI has not been configured.")
    return _provider.summarize_material(file_data, mime_type)


def suggest_questions(
    file_data: bytes, mime_type: str
) -> list[SuggestedQuestion]:
    if _provider is None:
        raise AIProviderNotConfigured("Knowledge Store AI has not been configured.")
    return _provider.suggest_questions(file_data, mime_type)
