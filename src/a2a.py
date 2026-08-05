"""A2A message envelope + trace.jsonl writer.

Every handoff between components is appended as one Envelope. TraceWriter
replaces only the lines belonging to the case_ids processed in this run,
so a full 50-case run is a full rewrite ("latest run only, no stale
appends") while a single `--case EC_0NN` debug run surgically replaces
just that case's lines.
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class Envelope:
    trace_id: str
    seq: int
    from_: str
    to: str
    type: str
    ts: str
    payload: dict[str, Any] = field(default_factory=dict)

    def to_json_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["from"] = d.pop("from_")
        return d


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class TraceWriter:
    def __init__(self) -> None:
        self._envelopes: list[Envelope] = []
        self._seq_by_case: dict[str, int] = {}

    def emit(self, trace_id: str, from_: str, to: str, type_: str, payload: dict[str, Any]) -> None:
        seq = self._seq_by_case.get(trace_id, 0)
        self._seq_by_case[trace_id] = seq + 1
        self._envelopes.append(
            Envelope(trace_id=trace_id, seq=seq, from_=from_, to=to, type=type_, ts=now_iso(), payload=payload)
        )

    def flush(self, trace_path: str | Path, case_ids_this_run: set[str]) -> None:
        trace_path = Path(trace_path)
        surviving_lines: list[str] = []

        if trace_path.exists():
            for line in trace_path.read_text().splitlines():
                if not line.strip():
                    continue
                try:
                    obj = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if obj.get("trace_id") not in case_ids_this_run:
                    surviving_lines.append(line)

        new_lines = [json.dumps(e.to_json_dict(), ensure_ascii=False) for e in self._envelopes]

        trace_path.parent.mkdir(parents=True, exist_ok=True)
        trace_path.write_text("\n".join(surviving_lines + new_lines) + "\n" if (surviving_lines or new_lines) else "")
