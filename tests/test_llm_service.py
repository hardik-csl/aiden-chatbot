import sys
import unittest
from pathlib import Path
from unittest.mock import patch

from langchain_core.messages import AIMessage

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from services import llm_service


class LLMServiceTests(unittest.TestCase):
    def test_generate_response_falls_back_to_gemini_on_transient_openai_error(self):
        with patch.object(llm_service, "call_openai", side_effect=RuntimeError("temporary")), \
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
