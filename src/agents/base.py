from typing import Dict, Any
from src.providers.factory import ProviderFactory


class BaseAgent:
    """
    Base Agent class for domain agents.
    Encapsulates agent identity, system prompt formatting, and LLM execution via ProviderFactory.
    """
    def __init__(self, agent_name: str, system_prompt: str = ""):
        self.agent_name = agent_name
        self.system_prompt = system_prompt
        self.provider = ProviderFactory.get_provider_for_agent(agent_name)

    def run(self, input_data: Dict[str, Any]) -> Dict[str, Any]:
        raise NotImplementedError("Subclasses must implement run()")

