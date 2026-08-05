from datetime import datetime, timezone
from typing import Dict, Any, List
from src.schemas import A2AEnvelope


class TraceLogger:
    """
    Manages sequence counter and appends trace records to memory and file.
    """
    def __init__(self, trace_id: str):
        self.trace_id = trace_id
        self.seq = 0
        self.traces: List[Dict[str, Any]] = []

    def create_envelope(
        self,
        from_agent: str,
        to_agent: str,
        msg_type: str,
        payload: Dict[str, Any]
    ) -> A2AEnvelope:
        self.seq += 1
        now_str = datetime.now(timezone.utc).isoformat()
        envelope = A2AEnvelope(
            trace_id=self.trace_id,
            seq=self.seq,
            **{"from": from_agent, "to": to_agent},
            type=msg_type,
            ts=now_str,
            payload=payload
        )
        self.traces.append(envelope.model_dump(by_alias=True))
        return envelope

    def get_traces(self) -> List[Dict[str, Any]]:
        return self.traces
