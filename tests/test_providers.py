import unittest
from src.providers.factory import ProviderFactory
from src.providers.openai_provider import OpenAIProvider
from src.providers.groq_provider import GroqProvider
from src.providers.openrouter_provider import OpenRouterProvider
from src.schemas import AgentFinding


class TestProvidersLayer(unittest.TestCase):
    def test_factory_instantiation(self):
        """Tests that ProviderFactory instantiates providers correctly for agents."""
        intake_provider = ProviderFactory.get_provider_for_agent("intake_agent")
        logistics_provider = ProviderFactory.get_provider_for_agent("logistics_agent")

        self.assertIsInstance(intake_provider, OpenAIProvider)
        self.assertEqual(intake_provider.model_name, "gpt-4o-mini")

        self.assertIsInstance(logistics_provider, GroqProvider)
        self.assertEqual(logistics_provider.model_name, "meta-llama/llama-3.2-3b-instruct")

    def test_provider_fallback_execution(self):
        """Tests structured fallback data parsing when API key is unconfigured."""
        provider = OpenRouterProvider(model_name="meta-llama/llama-3.2-3b-instruct", api_key="")
        fallback = {
            "agent": "test_agent",
            "signals": {"status": "ok"},
            "evidence_ids": ["order:123"],
            "data_complete": True,
            "note": "fallback note"
        }
        res = provider.generate_structured(
            prompt="test prompt",
            response_schema=AgentFinding,
            fallback_data=fallback
        )
        self.assertIsInstance(res, AgentFinding)
        self.assertEqual(res.agent, "test_agent")
        self.assertEqual(res.note, "fallback note")


if __name__ == "__main__":
    unittest.main()
