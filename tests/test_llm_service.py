import sys
import unittest
from types import SimpleNamespace
from pathlib import Path
from unittest.mock import patch

from langchain_core.messages import AIMessage
import httpx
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

    def test_call_openai_uses_http_fallback_when_sdk_missing(self):
        class _Response:
            status_code = 200

            def raise_for_status(self):
                return None

            def json(self):
                return {"choices": [{"message": {"content": "http response"}}]}

        with patch.object(llm_service, "ChatOpenAI", None), \
             patch.object(llm_service.httpx, "post", return_value=_Response()) as post_call:
            response = llm_service.call_openai([AIMessage(content="hello")])

        self.assertEqual(response.content, "http response")
        self.assertTrue(post_call.called)

    def test_generate_response_falls_back_to_gemini_on_transient_openai_error(self):
        with patch.object(llm_service, "call_openai", side_effect=RuntimeError("temporary")), \
             patch.object(llm_service, "_is_openai_transient_error", return_value=True), \
             patch.object(llm_service, "_is_openai_configuration_error", return_value=False), \
             patch.object(llm_service, "call_gemini", return_value=AIMessage(content="gemini response")) as gemini_call:
            response = llm_service.generate_response([AIMessage(content="hello")])

        self.assertEqual(response.content, "gemini response")
        self.assertTrue(gemini_call.called)

    def test_generate_response_falls_back_to_gemini_on_openai_rate_limit(self):
        request = httpx.Request("POST", "https://api.openai.com/v1/chat/completions")
        response = httpx.Response(429, request=request, text="rate limited")
        openai_error = httpx.HTTPStatusError("429", request=request, response=response)

        with patch.object(llm_service, "call_openai", side_effect=openai_error), \
             patch.object(llm_service, "_is_openai_transient_error", return_value=True), \
             patch.object(llm_service, "_is_openai_configuration_error", return_value=False), \
             patch.object(llm_service, "call_gemini", return_value=AIMessage(content="gemini response")) as gemini_call:
            response = llm_service.generate_response([AIMessage(content="hello")])

        self.assertEqual(response.content, "gemini response")
        self.assertTrue(gemini_call.called)

    def test_generate_response_does_not_fallback_on_configuration_error(self):
        with patch.object(llm_service, "call_openai", side_effect=RuntimeError("bad config")), \
             patch.object(llm_service, "_is_openai_transient_error", return_value=False), \
             patch.object(llm_service, "_is_openai_configuration_error", return_value=True), \
             patch.object(llm_service, "call_gemini") as gemini_call:
            with self.assertRaises(llm_service.LLMConfigurationError):
                llm_service.generate_response([AIMessage(content="hello")])

        gemini_call.assert_not_called()

    def test_generate_response_falls_back_to_gemini_on_invalid_openai_key(self):
        error = llm_service.LLMConfigurationError(
            "Error code: 401 - {'error': {'message': 'Incorrect API key provided', 'code': 'invalid_api_key'}}"
        )

        with patch.object(llm_service, "call_openai", side_effect=error), \
             patch.object(llm_service, "call_gemini", return_value=AIMessage(content="gemini response")) as gemini_call:
            response = llm_service.generate_response([AIMessage(content="hello")])

        self.assertEqual(response.content, "gemini response")
        self.assertTrue(gemini_call.called)

    def test_generate_response_raises_provider_error_when_both_providers_are_transiently_unavailable(self):
        with patch.object(llm_service, "call_openai", side_effect=RuntimeError("temporary")), \
             patch.object(llm_service, "_is_openai_transient_error", return_value=True), \
             patch.object(llm_service, "_is_openai_configuration_error", return_value=False), \
             patch.object(llm_service, "call_gemini", side_effect=RuntimeError("temporary")), \
             patch.object(llm_service, "_is_gemini_transient_error", return_value=True), \
             patch.object(llm_service, "_is_gemini_configuration_error", return_value=False):
            with self.assertRaises(llm_service.LLMProviderError):
                llm_service.generate_response([AIMessage(content="hello")])


if __name__ == "__main__":
    unittest.main()
