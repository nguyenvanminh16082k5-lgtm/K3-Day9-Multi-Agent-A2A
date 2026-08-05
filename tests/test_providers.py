import unittest
from src.providers.factory import ProviderFactory
from src.providers.openai_provider import OpenAIProvider
from src.providers.groq_provider import GroqProvider
from src.providers.together_provider import TogetherProvider
from src.providers.ollama_provider import OllamaProvider
from src.schemas import CaseContext


class TestProvidersLayer(unittest.TestCase):
    def test_factory_instantiation(self):
        """Tests that ProviderFactory instantiates providers correctly for agents."""
        intake_provider = ProviderFactory.get_provider_for_agent("intake_agent")
        logistics_provider = ProviderFactory.get_provider_for_agent("logistics_agent")

        self.assertIsInstance(intake_provider, OpenAIProvider)
        self.assertEqual(intake_provider.model_name, "gpt-4o-mini")

        self.assertIsInstance(logistics_provider, OllamaProvider)
        self.assertEqual(logistics_provider.model_name, "llama3.2:3b")

    def test_provider_fallback_execution(self):
        """Tests structured fallback data parsing when API key is unconfigured."""
        provider = OpenAIProvider(model_name="gpt-4o-mini", api_key="")
        fallback_data = {
            "case_id": "EC_001",
            "order_id": "e2a03ccf5ea816036608b2d8c3ab8e60",
            "claim_family": "late_delivery",
            "order_id_verified": True
        }
        res = provider.generate_structured(
            prompt="Parse intake case",
            response_schema=CaseContext,
            fallback_data=fallback_data
        )
        self.assertEqual(res.case_id, "EC_001")
        self.assertEqual(res.claim_family, "late_delivery")
        self.assertTrue(res.order_id_verified)


if __name__ == "__main__":
    unittest.main()
