from typing import Dict, Any
from src.llm_client import LLMClient


class BaseAgent:
    """
    Base Agent class for domain agents.
    Encapsulates agent identity, system prompt formatting, and LLM execution.
    """
    def __init__(self, agent_name: str, system_prompt: str = ""):
        self.agent_name = agent_name
        self.system_prompt = system_prompt
        self.llm_client = LLMClient()

    def run(self, input_data: Dict[str, Any]) -> Dict[str, Any]:
        raise NotImplementedError("Subclasses must implement run()")
