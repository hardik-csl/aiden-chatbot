import json
import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass, replace
from typing import Any, Iterable, List

from langchain_core.messages import BaseMessage, AIMessage

try:
    from langchain_google_genai import ChatGoogleGenerativeAI
except Exception:  # pragma: no cover - optional dependency surface
    ChatGoogleGenerativeAI = None

try:
    from google import genai as google_genai
    from google.genai import errors as google_genai_errors
except Exception:  # pragma: no cover - optional dependency surface
    google_genai = None
    google_genai_errors = None

try:
    from langchain_groq import ChatGroq
except Exception:  # pragma: no cover - optional dependency surface
    ChatGroq = None

try:
    from ..config import get_gemini_settings, get_groq_settings
except ImportError:  # pragma: no cover - allows direct top-level imports in tests/scripts
    from config import get_gemini_settings, get_groq_settings

_logger = logging.getLogger(__name__)


class LLMConfigurationError(RuntimeError):
    """Raised when required provider configuration is missing or invalid."""


class LLMProviderError(RuntimeError):
    """Raised when the configured provider fails for transient reasons."""


@dataclass(frozen=True)
class LLMSettings:
    gemini_api_key: str | None = None
    gemini_model: str = "gemini-3.5-flash"
    groq_api_key: str | None = None
    groq_model: str = "llama-3.3-70b-versatile"


_DEFAULT_SETTINGS = LLMSettings(
    gemini_api_key=get_gemini_settings()["api_key"],
    gemini_model=get_gemini_settings()["model"],
    groq_api_key=get_groq_settings()["api_key"],
    groq_model=get_groq_settings()["model"],
)


def get_llm_settings() -> LLMSettings:
    return _DEFAULT_SETTINGS


def set_llm_settings(
    *,
    gemini_api_key: str | None = None,
    gemini_model: str | None = None,
    groq_api_key: str | None = None,
    groq_model: str | None = None,
) -> None:
    """Override the in-process provider configuration."""
    global _DEFAULT_SETTINGS
    _DEFAULT_SETTINGS = replace(
        _DEFAULT_SETTINGS,
        gemini_api_key=_DEFAULT_SETTINGS.gemini_api_key if gemini_api_key is None else gemini_api_key,
        gemini_model=_DEFAULT_SETTINGS.gemini_model if gemini_model is None else gemini_model,
        groq_api_key=_DEFAULT_SETTINGS.groq_api_key if groq_api_key is None else groq_api_key,
        groq_model=_DEFAULT_SETTINGS.groq_model if groq_model is None else groq_model,
    )


def _invoke_chat_model(chat_model: Any, messages: Iterable[BaseMessage], output_schema: Any = None):
    runnable = chat_model.with_structured_output(output_schema) if output_schema else chat_model
    return runnable.invoke(list(messages))


def _message_role(message: BaseMessage) -> str:
    role = getattr(message, "type", None) or getattr(message, "role", None)
    if role in {"human", "user"}:
        return "user"
    if role in {"ai", "assistant"}:
        return "assistant"
    if role == "system":
        return "system"
    return "user"


def _message_content(message: BaseMessage) -> str:
    content = getattr(message, "content", "")
    return "" if content is None else str(content)


def _structured_output_instruction(output_schema: Any) -> str:
    field_names = _structured_output_field_names(output_schema)
    if field_names:
        fields_text = ", ".join(field_names)
        return (
            "Return ONLY valid JSON with the exact keys: "
            f"{fields_text}. Do not include markdown, code fences, or extra text."
        )
    return "Return ONLY valid JSON. Do not include markdown, code fences, or extra text."


def _structured_output_field_names(output_schema: Any) -> list[str]:
    if hasattr(output_schema, "model_fields"):
        return list(output_schema.model_fields.keys())
    if hasattr(output_schema, "__annotations__"):
        return list(output_schema.__annotations__.keys())
    return []


def _coerce_structured_response(output_schema: Any, content: str):
    try:
        payload = json.loads(content)
    except Exception:
        payload = content

    field_names = _structured_output_field_names(output_schema)
    if isinstance(payload, str):
        if len(field_names) == 1:
            payload = {field_names[0]: payload}
        else:
            raise RuntimeError("Structured output must be a JSON object, not a plain string.")
    elif not isinstance(payload, dict):
        if len(field_names) == 1 and payload is not None:
            payload = {field_names[0]: payload}
        else:
            raise RuntimeError("Structured output must be a JSON object.")

    if hasattr(output_schema, "model_validate"):
        return output_schema.model_validate(payload)
    return output_schema(**payload)


def _gemini_message_payload(messages: Iterable[BaseMessage]) -> tuple[str | None, list[dict[str, Any]]]:
    system_parts: list[str] = []
    contents: list[dict[str, Any]] = []
    for message in messages:
        role = getattr(message, "type", None) or getattr(message, "role", None)
        content = _message_content(message)
        if role == "system":
            if content:
                system_parts.append(content)
            continue
        gemini_role = "user" if role in {"human", "user"} else "model"
        contents.append({
            "role": gemini_role,
            "parts": [{"text": content}],
        })
    system_instruction = "\n\n".join(system_parts).strip() or None
    return system_instruction, contents


def _gemini_response_text(response: Any) -> str:
    text = getattr(response, "text", None)
    if text:
        return str(text)
    output_text = getattr(response, "output_text", None)
    if output_text:
        return str(output_text)
    candidates = getattr(response, "candidates", None) or []
    for candidate in candidates:
        content = getattr(candidate, "content", None)
        parts = getattr(content, "parts", None) or []
        for part in parts:
            part_text = getattr(part, "text", None)
            if part_text:
                return str(part_text)
    return ""


def _status_code_for_exception(exc: Exception) -> int | None:
    for attr in ("status_code", "code"):
        value = getattr(exc, attr, None)
        if isinstance(value, int):
            return value
        if hasattr(value, "value") and isinstance(value.value, int):
            return value.value
    response = getattr(exc, "response", None)
    if response is not None:
        value = getattr(response, "status_code", None)
        if isinstance(value, int):
            return value
    return None


def _has_transient_cause(exc: Exception) -> bool:
    current = exc
    while current is not None:
        current = getattr(current, "__cause__", None) or getattr(current, "__context__", None)
        if current is None:
            break
        status_code = _status_code_for_exception(current)
        if status_code in {429, 500, 502, 503, 504}:
            return True
    return False


def _available_exception_classes(*classes: Any) -> tuple[type[BaseException], ...]:
    return tuple(cls for cls in classes if isinstance(cls, type) and issubclass(cls, BaseException))


def _is_gemini_configuration_error(exc: Exception) -> bool:
    status_code = _status_code_for_exception(exc)
    if status_code in {400, 401, 403, 404, 422}:
        return True
    if google_genai_errors is None:
        return False
    config_errors = _available_exception_classes(
        getattr(google_genai_errors, "ClientError", None),
    )
    return isinstance(exc, config_errors)


def _is_gemini_transient_error(exc: Exception) -> bool:
    if google_genai_errors is not None and isinstance(exc, getattr(google_genai_errors, "ServerError", tuple())):
        return True
    status_code = _status_code_for_exception(exc)
    if status_code in {429, 500, 502, 503, 504}:
        return True
    if _has_transient_cause(exc):
        return True
    message = str(exc).lower()
    transient_markers = [
        "rate limit",
        "quota",
        "resource exhausted",
        "timeout",
        "timed out",
        "connection error",
        "service unavailable",
        "internal server error",
        "bad gateway",
        "gateway timeout",
    ]
    return any(marker in message for marker in transient_markers)


def _is_transient_error(exc: Exception) -> bool:
    status_code = _status_code_for_exception(exc)
    if status_code in {429, 500, 502, 503, 504}:
        return True
    if _has_transient_cause(exc):
        return True
    message = str(exc).lower()
    transient_markers = [
        "rate limit",
        "quota",
        "resource exhausted",
        "timeout",
        "timed out",
        "connection error",
        "service unavailable",
        "internal server error",
        "bad gateway",
        "gateway timeout",
    ]
    return any(marker in message for marker in transient_markers)


def _call_gemini_sdk(
    messages: Iterable[BaseMessage],
    *,
    temperature: float = 0.0,
    output_schema: Any = None,
    model: str | None = None,
    settings: LLMSettings | None = None,
):
    settings = settings or get_llm_settings()
    if not settings.gemini_api_key:
        raise LLMConfigurationError("Gemini API key is not configured.")
    if google_genai is None:
        raise LLMConfigurationError("Gemini support is not installed.")

    system_instruction, contents = _gemini_message_payload(messages)
    client = google_genai.Client(api_key=settings.gemini_api_key)
    config_kwargs: dict[str, Any] = {"temperature": temperature}
    if system_instruction:
        config_kwargs["system_instruction"] = system_instruction
    if output_schema:
        config_kwargs["responseMimeType"] = "application/json"
    config = google_genai.types.GenerateContentConfig(**config_kwargs)
    response = client.models.generate_content(
        model=model or settings.gemini_model,
        contents=contents,
        config=config,
    )
    if output_schema:
        return _coerce_structured_response(output_schema, _gemini_response_text(response))
    return AIMessage(content=_gemini_response_text(response))


def call_gemini(
    messages: Iterable[BaseMessage],
    *,
    temperature: float = 0.0,
    output_schema: Any = None,
    model: str | None = None,
    settings: LLMSettings | None = None,
):
    settings = settings or get_llm_settings()
    if google_genai is not None:
        return _call_gemini_sdk(
            messages,
            temperature=temperature,
            output_schema=output_schema,
            model=model,
            settings=settings,
        )
    if not settings.gemini_api_key:
        raise LLMConfigurationError("Gemini API key is not configured.")
    if ChatGoogleGenerativeAI is None:
        raise LLMConfigurationError("Gemini support is not installed.")

    chat_model = ChatGoogleGenerativeAI(
        model=model or settings.gemini_model,
        temperature=temperature,
        google_api_key=settings.gemini_api_key,
    )
    return _invoke_chat_model(chat_model, messages, output_schema)


class BaseLLMProvider(ABC):
    @abstractmethod
    def generate(self, messages: Iterable[BaseMessage], *, temperature: float = 0.0, output_schema: Any = None, model: str | None = None) -> Any:
        pass

    @abstractmethod
    def is_available(self) -> bool:
        pass

    @abstractmethod
    def provider_name(self) -> str:
        pass


class GeminiProvider(BaseLLMProvider):
    def __init__(self, settings: LLMSettings):
        self.settings = settings

    def is_available(self) -> bool:
        return bool(self.settings.gemini_api_key) and (google_genai is not None or ChatGoogleGenerativeAI is not None)

    def provider_name(self) -> str:
        return "Gemini"

    def generate(self, messages: Iterable[BaseMessage], *, temperature: float = 0.0, output_schema: Any = None, model: str | None = None) -> Any:
        return call_gemini(
            messages,
            temperature=temperature,
            output_schema=output_schema,
            model=model,
            settings=self.settings,
        )


class GroqProvider(BaseLLMProvider):
    def __init__(self, settings: LLMSettings):
        self.settings = settings

    def is_available(self) -> bool:
        return bool(self.settings.groq_api_key) and ChatGroq is not None

    def provider_name(self) -> str:
        return "Groq"

    def generate(self, messages: Iterable[BaseMessage], *, temperature: float = 0.0, output_schema: Any = None, model: str | None = None) -> Any:
        chat = ChatGroq(
            model_name=model or self.settings.groq_model,
            api_key=self.settings.groq_api_key,
            temperature=temperature,
        )
        if output_schema:
            chat = chat.with_structured_output(output_schema)
        return chat.invoke(list(messages))


class ProviderManager:
    def __init__(self, providers: List[BaseLLMProvider]):
        self.providers = providers

    def generate(self, messages: Iterable[BaseMessage], *, temperature: float = 0.0, output_schema: Any = None, model: str | None = None) -> Any:
        last_error: Exception | None = None
        for provider in self.providers:
            if not provider.is_available():
                continue
            try:
                _logger.info("LLM request handled by provider=%s", provider.provider_name())
                return provider.generate(
                    messages,
                    temperature=temperature,
                    output_schema=output_schema,
                    model=model,
                )
            except LLMConfigurationError:
                raise
            except Exception as exc:
                if _is_transient_error(exc):
                    _logger.warning("Provider %s transient error: %s", provider.provider_name(), exc)
                    last_error = exc
                    continue
                raise LLMConfigurationError(str(exc)) from exc

        if last_error is not None:
            raise LLMProviderError("All LLM providers failed.") from last_error
        raise LLMProviderError("No LLM providers are configured.")


def _build_provider_manager(settings: LLMSettings | None = None) -> ProviderManager:
    settings = settings or get_llm_settings()
    providers: List[BaseLLMProvider] = []
    if settings.gemini_api_key:
        providers.append(GeminiProvider(settings))
    if settings.groq_api_key:
        providers.append(GroqProvider(settings))
    return ProviderManager(providers)


def generate_response(
    messages: Iterable[BaseMessage],
    *,
    temperature: float = 0.0,
    output_schema: Any = None,
    gemini_model: str | None = None,
    settings: LLMSettings | None = None,
):
    settings = settings or get_llm_settings()
    try:
        return _build_provider_manager(settings).generate(
            messages,
            temperature=temperature,
            output_schema=output_schema,
            model=gemini_model,
        )
    except LLMConfigurationError as exc:
        raise LLMConfigurationError(str(exc)) from exc
    except LLMProviderError as exc:
        raise LLMProviderError(
            "All AI providers are temporarily unavailable. Please try again in a moment."
        ) from exc
    except Exception as exc:
        raise LLMConfigurationError(str(exc)) from exc
