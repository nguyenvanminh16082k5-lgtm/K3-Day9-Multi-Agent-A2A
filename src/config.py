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

# Model Configuration (<= 10B Parameters constraint)
MODEL_NAME = os.getenv("MODEL_NAME", "gemini-2.5-flash")  # Example model name compliant with <= 10B constraint
PARAM_SIZE = os.getenv("PARAM_SIZE", "<=10B")
FRAMEWORK_NAME = "Custom-MultiAgent-A2A"

# Ensure essential output directories exist
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
LOGGING_DIR.mkdir(parents=True, exist_ok=True)
