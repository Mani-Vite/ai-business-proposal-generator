"""Clean presentation text produced by the proposal assistant."""

from emoji import replace_emoji


def without_emoji(text: str) -> str:
    # Preserve these symbols when used without an emoji presentation selector.
    return replace_emoji(
        text, replace=lambda char, _: char if char in {"©", "®", "™"} else ""
    )


def clean_generated_text(value):
    if isinstance(value, str):
        return without_emoji(value)
    if isinstance(value, list):
        return [clean_generated_text(item) for item in value]
    if isinstance(value, dict):
        return {key: clean_generated_text(item) for key, item in value.items()}
    return value
