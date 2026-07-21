import logging
import json
import os
from dataclasses import dataclass, replace
from typing import Any, Iterable

import httpx
from langchain_core.messages import BaseMessage, AIMessage

try:
    from langchain_openai import ChatOpenAI
except Exception:  # pragma: no cover - optional dependency surface
    ChatOpenAI = None

try:
    from openai import (
        APIConnectionError,
        APITimeoutError,
        APIStatusError,
        AuthenticationError,
        BadRequestError,
        ConflictError,
        InternalServerError,
        NotFoundError,
        PermissionDeniedError,
        RateLimitError,
        UnprocessableEntityError,
    )
except Exception:  # pragma: no cover - optional dependency surface
    class _OpenAIBaseError(Exception):
        pass

    class APIConnectionError(_OpenAIBaseError):
        pass

    class APITimeoutError(_OpenAIBaseError):
        pass

    class APIStatusError(_OpenAIBaseError):
        pass

    class AuthenticationError(_OpenAIBaseError):
        pass

    class BadRequestError(_OpenAIBaseError):
        pass

    class ConflictError(_OpenAIBaseError):
        pass

    class InternalServerError(_OpenAIBaseError):
        pass

    class NotFoundError(_OpenAIBaseError):
        pass

    class PermissionDeniedError(_OpenAIBaseError):
        pass

    class RateLimitError(_OpenAIBaseError):
        pass

    class UnprocessableEntityError(_OpenAIBaseError):
        pass

try:
    from ..config import get_gemini_settings, get_openai_settings
except ImportError:  # pragma: no cover - allows direct top-level imports in tests
    from config import get_gemini_settings, get_openai_settings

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


_logger = logging.getLogger(__name__)


class LLMConfigurationError(RuntimeError):
    """Raised when required provider configuration is missing or invalid."""


class LLMProviderError(RuntimeError):
    """Raised when all enabled providers fail for transient reasons."""


@dataclass(frozen=True)
class LLMSettings:
    openai_api_key: str | None
    openai_model: str
    gemini_api_key: str | None
    gemini_model: str


_DEFAULT_SETTINGS = LLMSettings(
    openai_api_key=get_openai_settings()["api_key"],
    openai_model=get_openai_settings()["model"],
    gemini_api_key=get_gemini_settings()["api_key"],
    gemini_model=get_gemini_settings()["model"],
)


def get_llm_settings() -> LLMSettings:
    return _DEFAULT_SETTINGS


def set_llm_settings(
    *,
    openai_api_key: str | None = None,
    openai_model: str | None = None,
    gemini_api_key: str | None = None,
    gemini_model: str | None = None,
) -> None:
    """Override the in-process provider configuration."""
    global _DEFAULT_SETTINGS
    _DEFAULT_SETTINGS = replace(
        _DEFAULT_SETTINGS,
        openai_api_key=_DEFAULT_SETTINGS.openai_api_key if openai_api_key is None else openai_api_key,
        openai_model=_DEFAULT_SETTINGS.openai_model if openai_model is None else openai_model,
        gemini_api_key=_DEFAULT_SETTINGS.gemini_api_key if gemini_api_key is None else gemini_api_key,
        gemini_model=_DEFAULT_SETTINGS.gemini_model if gemini_model is None else gemini_model,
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
    field_names = []
    if hasattr(output_schema, "model_fields"):
        field_names = list(output_schema.model_fields.keys())
    elif hasattr(output_schema, "__annotations__"):
        field_names = list(output_schema.__annotations__.keys())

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
    candidates = getattr(response, "candidates", None) or []
    for candidate in candidates:
        content = getattr(candidate, "content", None)
        parts = getattr(content, "parts", None) or []
        for part in parts:
            part_text = getattr(part, "text", None)
            if part_text:
                return str(part_text)
    return ""


def _call_openai_http(
    messages: Iterable[BaseMessage],
    *,
    temperature: float = 0.0,
    output_schema: Any = None,
    model: str | None = None,
    settings: LLMSettings | None = None,
):
    settings = settings or get_llm_settings()
    if not settings.openai_api_key:
        raise LLMConfigurationError("OpenAI API key is not configured.")

    payload_messages = [{"role": _message_role(message), "content": _message_content(message)} for message in messages]
    if output_schema:
        payload_messages.append(
            {
                "role": "system",
                "content": _structured_output_instruction(output_schema),
            }
        )

    payload = {
        "model": model or settings.openai_model,
        "messages": payload_messages,
        "temperature": temperature,
    }
    if output_schema:
        payload["response_format"] = {"type": "json_object"}

    try:
        response = httpx.post(
            "https://api.openai.com/v1/chat/completions",
            headers={"Authorization": f"Bearer {settings.openai_api_key}"},
            json=payload,
            timeout=120.0,
        )
    except httpx.TimeoutException as exc:
        raise exc
    except httpx.NetworkError as exc:
        raise exc

    if response.status_code >= 400:
        if response.status_code in {429, 500, 502, 503, 504}:
            response.raise_for_status()
        if response.status_code in {400, 401, 403, 404, 422}:
            raise LLMConfigurationError(
                f"OpenAI request failed with HTTP {response.status_code}: {response.text.strip()}"
            )
        response.raise_for_status()

    data = response.json()
    choices = data.get("choices") or []
    if not choices:
        raise RuntimeError("OpenAI response did not include any choices.")

    content = choices[0].get("message", {}).get("content", "")
    if output_schema:
        try:
            return _coerce_structured_response(output_schema, content)
        except Exception as exc:
            raise RuntimeError(f"OpenAI returned invalid structured output: {exc}") from exc
    return AIMessage(content=content)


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
        if isinstance(
            current,
            (
                httpx.TimeoutException,
                httpx.NetworkError,
            ),
        ):
            return True
        current = getattr(current, "__cause__", None) or getattr(current, "__context__", None)
    return False


def _available_exception_classes(*classes: Any) -> tuple[type[BaseException], ...]:
    return tuple(cls for cls in classes if isinstance(cls, type) and issubclass(cls, BaseException))


def _is_openai_configuration_error(exc: Exception) -> bool:
    return isinstance(
        exc,
        (
            BadRequestError,
            AuthenticationError,
            PermissionDeniedError,
            NotFoundError,
            UnprocessableEntityError,
            ConflictError,
        ),
    )


def _is_openai_auth_error(exc: Exception) -> bool:
    text = str(exc).lower()
    if "invalid_api_key" in text or "incorrect api key" in text or "api key is not configured" in text:
        return True
    return isinstance(exc, AuthenticationError)


def _is_openai_transient_error(exc: Exception) -> bool:
    if isinstance(exc, (RateLimitError, APITimeoutError, APIConnectionError, InternalServerError)):
        return True
    if isinstance(exc, APIStatusError):
        status_code = getattr(exc, "status_code", None)
        return status_code in {429, 500, 502, 503, 504}
    if isinstance(exc, (httpx.TimeoutException, httpx.NetworkError)):
        return True
    if _has_transient_cause(exc):
        return True
    status_code = _status_code_for_exception(exc)
    return status_code in {429, 500, 502, 503, 504}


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
    return status_code in {429, 500, 502, 503, 504} or _has_transient_cause(exc)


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
    if output_schema:
        config_kwargs["responseMimeType"] = "application/json"
    config = google_genai.types.GenerateContentConfig(**config_kwargs)
    response = client.models.generate_content(
        model=model or settings.gemini_model,
        contents=contents,
        config=config,
        system_instruction=system_instruction,
    )
    if output_schema:
        return _coerce_structured_response(output_schema, _gemini_response_text(response))
    return AIMessage(content=_gemini_response_text(response))


def call_openai(messages: Iterable[BaseMessage], *, temperature: float = 0.0, output_schema: Any = None, model: str | None = None, settings: LLMSettings | None = None):
    settings = settings or get_llm_settings()
    if not settings.openai_api_key:
        raise LLMConfigurationError("OpenAI API key is not configured.")
    if ChatOpenAI is not None:
        chat_model = ChatOpenAI(
            model=model or settings.openai_model,
            temperature=temperature,
            openai_api_key=settings.openai_api_key,
        )
        return _invoke_chat_model(chat_model, messages, output_schema)
    return _call_openai_http(
        messages,
        temperature=temperature,
        output_schema=output_schema,
        model=model,
        settings=settings,
    )


def call_gemini(messages: Iterable[BaseMessage], *, temperature: float = 0.0, output_schema: Any = None, model: str | None = None, settings: LLMSettings | None = None):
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


def generate_response(
    messages: Iterable[BaseMessage],
    *,
    temperature: float = 0.0,
    output_schema: Any = None,
    openai_model: str | None = None,
    gemini_model: str | None = None,
    settings: LLMSettings | None = None,
):
    settings = settings or get_llm_settings()

    try:
        return call_openai(
            messages,
            temperature=temperature,
            output_schema=output_schema,
            model=openai_model,
            settings=settings,
        )
    except Exception as exc:
        if _is_openai_auth_error(exc):
            _logger.warning("OpenAI API key rejected, retrying with Gemini: %s", exc)
            try:
                return call_gemini(
                    messages,
                    temperature=temperature,
                    output_schema=output_schema,
                    model=gemini_model,
                    settings=settings,
                )
            except Exception as gemini_exc:
                if isinstance(gemini_exc, LLMConfigurationError) or _is_gemini_configuration_error(gemini_exc):
                    raise LLMConfigurationError(str(gemini_exc)) from gemini_exc
                if _is_gemini_transient_error(gemini_exc):
                    raise LLMProviderError(
                        "Both OpenAI and Gemini are temporarily unavailable. Please try again in a moment."
                    ) from gemini_exc
                raise LLMConfigurationError(str(gemini_exc)) from gemini_exc

        if isinstance(exc, LLMConfigurationError) or _is_openai_configuration_error(exc):
            raise LLMConfigurationError(str(exc)) from exc
        if not _is_openai_transient_error(exc):
            raise LLMConfigurationError(str(exc)) from exc

        _logger.warning("OpenAI failed with a transient error, retrying with Gemini: %s", exc)
        try:
            return call_gemini(
                messages,
                temperature=temperature,
                output_schema=output_schema,
                model=gemini_model,
                settings=settings,
            )
        except Exception as gemini_exc:
            if isinstance(gemini_exc, LLMConfigurationError) or _is_gemini_configuration_error(gemini_exc):
                raise LLMConfigurationError(str(gemini_exc)) from gemini_exc
            if _is_gemini_transient_error(gemini_exc):
                raise LLMProviderError(
                    "Both OpenAI and Gemini are temporarily unavailable. Please try again in a moment."
                ) from gemini_exc
            raise LLMConfigurationError(str(gemini_exc)) from gemini_exc
