import json
from pathlib import Path
from typing import Dict, Any, List
from src.config import OUTPUT_DIR, TRACE_FILE, METADATA_FILE, PARAM_SIZE, FRAMEWORK_NAME, AGENT_CONFIG


class OutputWriter:
    """
    Writer layer: Serializes output JSONs and maintains audit logs (trace.jsonl, metadata.json).
    """
    @staticmethod
    def save_case_output(case_id: str, data: Dict[str, Any], output_dir: Path = OUTPUT_DIR) -> Path:
        output_dir.mkdir(parents=True, exist_ok=True)
        file_path = output_dir / f"{case_id}.json"
        with open(file_path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        return file_path

    @staticmethod
    def write_traces(traces: List[Dict[str, Any]], trace_file: Path = TRACE_FILE, clear_first: bool = False) -> None:
        mode = "w" if clear_first else "a"
        with open(trace_file, mode, encoding="utf-8") as f:
            for trace in traces:
                f.write(json.dumps(trace, ensure_ascii=False) + "\n")

    @staticmethod
    def update_metadata(total_cases: int = 50, metadata_file: Path = METADATA_FILE) -> Path:
        agent_models = {agent: cfg["model"] for agent, cfg in AGENT_CONFIG.items()}
        metadata = {
            "model": agent_models.get("intake_agent", "gpt-4o-mini"),
            "agent_models": agent_models,
            "parameter_size": PARAM_SIZE,
            "framework": FRAMEWORK_NAME,
            "runtime": "python3",
            "processed_cases": total_cases
        }
        with open(metadata_file, "w", encoding="utf-8") as f:
            json.dump(metadata, f, indent=2, ensure_ascii=False)
        return metadata_file
