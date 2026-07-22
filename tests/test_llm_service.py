import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from langchain_core.messages import AIMessage
from pydantic import BaseModel

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from services import llm_service
from services.llm_service import (
    GeminiProvider,
    GroqProvider,
    ProviderManager,
    LLMConfigurationError,
    LLMProviderError,
    LLMSettings,
    _build_provider_manager,
)


class LLMServiceTests(unittest.TestCase):
    class IntentRouter(BaseModel):
        intent: str

    def test_call_gemini_uses_direct_sdk_when_available(self):
        class _Response:
            text = "gemini response"

        class _Models:
            def generate_content(self, **kwargs):
                self.kwargs = kwargs
                return _Response()

        class _Client:
            def __init__(self, api_key):
                self.api_key = api_key
                self.models = _Models()

        fake_genai = SimpleNamespace(
            Client=_Client,
            types=SimpleNamespace(GenerateContentConfig=lambda **kwargs: kwargs),
        )

        with patch.object(llm_service, "google_genai", fake_genai), \
             patch.object(llm_service, "ChatGoogleGenerativeAI", None):
            response = llm_service.call_gemini([AIMessage(content="hello")])

        self.assertEqual(response.content, "gemini response")

    def test_call_gemini_accepts_plain_string_for_single_field_schema(self):
        class _Response:
            text = "continue_module"

        class _Models:
            def generate_content(self, **kwargs):
                self.kwargs = kwargs
                return _Response()

        class _Client:
            def __init__(self, api_key):
                self.api_key = api_key
                self.models = _Models()

        fake_genai = SimpleNamespace(
            Client=_Client,
            types=SimpleNamespace(GenerateContentConfig=lambda **kwargs: kwargs),
        )

        with patch.object(llm_service, "google_genai", fake_genai), \
             patch.object(llm_service, "ChatGoogleGenerativeAI", None):
            response = llm_service.call_gemini(
                [AIMessage(content="hello")],
                output_schema=self.IntentRouter,
            )

        self.assertEqual(response.intent, "continue_module")

    def test_generate_response_uses_gemini_only(self):
        with patch.object(llm_service, "call_gemini", return_value=AIMessage(content="gemini response")) as gemini_call:
            response = llm_service.generate_response([AIMessage(content="hello")])

        self.assertEqual(response.content, "gemini response")
        gemini_call.assert_called_once()

    def test_generate_response_raises_configuration_error(self):
        with patch.object(llm_service, "call_gemini", side_effect=RuntimeError("bad config")), \
             patch.object(llm_service, "_is_gemini_configuration_error", return_value=True):
            with self.assertRaises(llm_service.LLMConfigurationError):
                llm_service.generate_response([AIMessage(content="hello")])

    def test_generate_response_raises_configuration_error_on_unexpected_failure(self):
        with patch.object(llm_service, "call_gemini", side_effect=RuntimeError("unexpected")):
            with self.assertRaises(llm_service.LLMConfigurationError):
                llm_service.generate_response([AIMessage(content="hello")])


class ProviderManagerTests(unittest.TestCase):
    class IntentRouter(BaseModel):
        intent: str

    def test_manager_uses_first_available_provider(self):
        provider = GeminiProvider(LLMSettings(gemini_api_key="fake-key", gemini_model="gemini-3.5-flash"))
        manager = ProviderManager([provider])

        with patch.object(llm_service, "call_gemini", return_value=AIMessage(content="gemini response")) as gemini_call:
            response = manager.generate([AIMessage(content="hello")])

        self.assertEqual(response.content, "gemini response")
        gemini_call.assert_called_once()

    def test_manager_falls_back_to_groq_on_gemini_transient_error(self):
        gemini_provider = GeminiProvider(LLMSettings(gemini_api_key="fake-key", gemini_model="gemini-3.5-flash"))
        groq_provider = GroqProvider(LLMSettings(groq_api_key="fake-key", groq_model="llama-3.3-70b-versatile"))
        manager = ProviderManager([gemini_provider, groq_provider])

        fake_response = AIMessage(content="groq fallback")
        with patch.object(llm_service, "call_gemini", side_effect=RuntimeError("gemini transient")), \
             patch.object(llm_service, "_is_transient_error", return_value=True), \
             patch.object(GroqProvider, "is_available", return_value=True), \
             patch.object(GroqProvider, "generate", return_value=fake_response) as groq_call:
            response = manager.generate([AIMessage(content="hello")])

        self.assertEqual(response.content, "groq fallback")
        groq_call.assert_called_once()

    def test_manager_raises_configuration_error_on_permanent_failure(self):
        provider = GeminiProvider(LLMSettings(gemini_api_key="fake-key", gemini_model="gemini-3.5-flash"))
        manager = ProviderManager([provider])

        with patch.object(llm_service, "call_gemini", side_effect=RuntimeError("bad key")), \
             patch.object(llm_service, "_is_transient_error", return_value=False):
            with self.assertRaises(LLMConfigurationError):
                manager.generate([AIMessage(content="hello")])

    def test_manager_raises_provider_error_when_all_providers_fail(self):
        gemini_provider = GeminiProvider(LLMSettings(gemini_api_key="fake-key", gemini_model="gemini-3.5-flash"))
        groq_provider = GroqProvider(LLMSettings(groq_api_key="fake-key", groq_model="llama-3.3-70b-versatile"))
        manager = ProviderManager([gemini_provider, groq_provider])

        with patch.object(llm_service, "call_gemini", side_effect=RuntimeError("gemini down")), \
             patch.object(GroqProvider, "is_available", return_value=True), \
             patch.object(GroqProvider, "generate", side_effect=RuntimeError("groq down")), \
             patch.object(llm_service, "_is_transient_error", return_value=True):
            with self.assertRaises(LLMProviderError):
                manager.generate([AIMessage(content="hello")])

    def test_manager_skips_unavailable_providers(self):
        gemini_provider = GeminiProvider(LLMSettings(gemini_api_key=None, gemini_model="gemini-3.5-flash"))
        groq_provider = GroqProvider(LLMSettings(groq_api_key="fake-key", groq_model="llama-3.3-70b-versatile"))
        manager = ProviderManager([gemini_provider, groq_provider])

        fake_response = AIMessage(content="groq only")
        with patch.object(GroqProvider, "is_available", return_value=True), \
             patch.object(GroqProvider, "generate", return_value=fake_response) as groq_call:
            response = manager.generate([AIMessage(content="hello")])

        self.assertEqual(response.content, "groq only")
        groq_call.assert_called_once()

    def test_gemini_provider_is_available_with_api_key(self):
        provider = GeminiProvider(LLMSettings(gemini_api_key="fake-key", gemini_model="gemini-3.5-flash"))
        with patch.object(llm_service, "google_genai", SimpleNamespace(Client=object)), \
             patch.object(llm_service, "ChatGoogleGenerativeAI", None):
            self.assertTrue(provider.is_available())

    def test_groq_provider_is_not_available_without_api_key(self):
        provider = GroqProvider(LLMSettings(groq_api_key=None, groq_model="llama-3.3-70b-versatile"))
        self.assertFalse(provider.is_available())

    def test_gemini_provider_logs_provider_name(self):
        provider = GeminiProvider(LLMSettings(gemini_api_key="fake-key", gemini_model="gemini-3.5-flash"))
        self.assertEqual(provider.provider_name(), "Gemini")

    def test_groq_provider_logs_provider_name(self):
        provider = GroqProvider(LLMSettings(groq_api_key="fake-key", groq_model="llama-3.3-70b-versatile"))
        self.assertEqual(provider.provider_name(), "Groq")

    def test_build_provider_manager_returns_gemini_only(self):
        settings = LLMSettings(gemini_api_key="fake-key", gemini_model="gemini-3.5-flash", groq_api_key=None)
        manager = _build_provider_manager(settings)
        self.assertEqual(len(manager.providers), 1)
        self.assertIsInstance(manager.providers[0], GeminiProvider)

    def test_build_provider_manager_returns_groq_only(self):
        settings = LLMSettings(gemini_api_key=None, gemini_model="gemini-3.5-flash", groq_api_key="fake-key")
        manager = _build_provider_manager(settings)
        self.assertEqual(len(manager.providers), 1)
        self.assertIsInstance(manager.providers[0], GroqProvider)

    def test_build_provider_manager_returns_both(self):
        settings = LLMSettings(gemini_api_key="fake-key", gemini_model="gemini-3.5-flash", groq_api_key="fake-key")
        manager = _build_provider_manager(settings)
        self.assertEqual(len(manager.providers), 2)
        self.assertIsInstance(manager.providers[0], GeminiProvider)
        self.assertIsInstance(manager.providers[1], GroqProvider)

    def test_build_provider_manager_returns_none_when_no_keys(self):
        settings = LLMSettings(gemini_api_key=None, gemini_model="gemini-3.5-flash", groq_api_key=None)
        manager = _build_provider_manager(settings)
        self.assertEqual(len(manager.providers), 0)


if __name__ == "__main__":
    unittest.main()
