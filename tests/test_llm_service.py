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

    def test_generate_response_raises_provider_error_on_transient_failure(self):
        with patch.object(llm_service, "call_gemini", side_effect=RuntimeError("temporary")), \
             patch.object(llm_service, "_is_gemini_configuration_error", return_value=False), \
             patch.object(llm_service, "_is_gemini_transient_error", return_value=True):
            with self.assertRaises(llm_service.LLMProviderError):
                llm_service.generate_response([AIMessage(content="hello")])


if __name__ == "__main__":
    unittest.main()
