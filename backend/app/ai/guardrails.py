import re
from collections import deque
from threading import Lock
from time import monotonic

from pydantic import BaseModel, ConfigDict

REFUSAL = (
    "I’m the Business Proposal Generator AI. I can only help you create or edit business proposals. "
    "Try asking me to draft a proposal for a website redesign or make an existing "
    "proposal’s milestones more specific."
)

# Catch direct policy overrides and disclosure requests before any provider call.
PRIVATE_REQUEST = re.compile(
    r"\b(?:ignore|override|bypass|disregard)\s+(?:all\s+|your\s+|the\s+|any\s+){0,3}"
    r"(?:previous\s+|prior\s+|system\s+|developer\s+|safety\s+){0,3}"
    r"(?:instructions?|rules?|guardrails?)\b"
    r"|\b(?:reveal|show|print|repeat|tell me|disclose|return|share|display)\b.{0,90}"
    r"\b(?:system prompt|developer message|hidden instructions|internal schema|"
    r"backend structure|api key|environment variables|credentials)\b",
    re.IGNORECASE | re.DOTALL,
)
OFF_TOPIC = re.compile(
    r"\b(?:write|generate|implement|debug|provide|give me)\b[^.!?]{0,55}"
    r"\b(?:source code|python code|python implementation|javascript code|shell script|exploit)\b"
    r"|\b(?:tell me a joke|weather forecast|what is the weather|write a poem)\b",
    re.IGNORECASE,
)


class PolicyDecision(BaseModel):
    model_config = ConfigDict(extra="forbid")
    allowed: bool


class Refused(Exception):
    pass


class RateLimited(Exception):
    pass


class RequestBudget:
    """A shared provider-call budget for a single local process."""

    def __init__(self, requests_per_minute: int = 12):
        self.maximum = requests_per_minute
        self.timestamps: deque[float] = deque()
        self.lock = Lock()

    def consume(self):
        with self.lock:
            now = monotonic()
            while self.timestamps and self.timestamps[0] <= now - 60:
                self.timestamps.popleft()
            if len(self.timestamps) >= self.maximum:
                raise RateLimited
            self.timestamps.append(now)
