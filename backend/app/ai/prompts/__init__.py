"""Load server-side AI instructions independently of the working directory."""

from importlib.resources import files


def _read_prompt(group: str, filename: str) -> str:
    resource = files(__package__).joinpath(group, filename)
    text = resource.read_text(encoding="utf-8").strip()
    if not text:
        raise ValueError(f"AI prompt is empty: {group}/{filename}")
    return text


INPUT_POLICY = _read_prompt("guardrails", "input_policy.txt")
OUTPUT_REVIEW = _read_prompt("guardrails", "output_review.txt")
PROPOSAL_GENERATION = _read_prompt("proposals", "generate.txt")
PROPOSAL_CHAT = _read_prompt("proposals", "chat.txt")
