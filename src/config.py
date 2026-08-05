import os
from pathlib import Path
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

# Base Directory Paths
BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
INPUT_DIR = BASE_DIR / "input"
OUTPUT_DIR = BASE_DIR / "output"
LOGGING_DIR = BASE_DIR / "logging"
TRACE_FILE = LOGGING_DIR / "trace.jsonl"
METADATA_FILE = LOGGING_DIR / "metadata.json"

# API Keys & Endpoints (Excluding Gemini)
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")
TOGETHER_API_KEY = os.getenv("TOGETHER_API_KEY", "")
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY", "")

# Heterogeneous Agent-to-Model Mapping (<= 10B Parameters constraint)
AGENT_CONFIG = {
    "intake_agent": {
        "provider": os.getenv("INTAKE_AGENT_PROVIDER", "openai"),
        "model": os.getenv("INTAKE_AGENT_MODEL", "gpt-4o-mini"),
    },
    "fulfillment_agent": {
        "provider": os.getenv("FULFILLMENT_AGENT_PROVIDER", "openai"),
        "model": os.getenv("FULFILLMENT_AGENT_MODEL", "gpt-4o-mini"),
    },
    "logistics_agent": {
        "provider": os.getenv("LOGISTICS_AGENT_PROVIDER", "openrouter"),
        "model": os.getenv("LOGISTICS_AGENT_MODEL", "meta-llama/llama-3.2-3b-instruct"),
    },
    "finance_agent": {
        "provider": os.getenv("FINANCE_AGENT_PROVIDER", "openai"),
        "model": os.getenv("FINANCE_AGENT_MODEL", "gpt-4o-mini"),
    },
    "adjudicator_agent": {
        "provider": os.getenv("ADJUDICATOR_AGENT_PROVIDER", "openai"),
        "model": os.getenv("ADJUDICATOR_AGENT_MODEL", "gpt-4o-mini"),
    },
}

# Metadata reporting defaults
DEFAULT_PRIMARY_MODEL = os.getenv("INTAKE_AGENT_MODEL", "gpt-4o-mini")
MODEL_NAME = DEFAULT_PRIMARY_MODEL
PARAM_SIZE = "<=10B"
FRAMEWORK_NAME = "Custom-MultiAgent-Heterogeneous-A2A"

# Ensure essential output directories exist
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
LOGGING_DIR.mkdir(parents=True, exist_ok=True)
