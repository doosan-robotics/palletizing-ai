"""Robust JSON parser for Cosmos Reason2 output.

Reference: nvidia-doosan-umanoide/reasoning/parser.py
Changes:
- Removed domain-specific normalize functions (stacking -> palletizing)
- Removed TypedDict imports (Pydantic v2 only)
- Core 7-step fallback parsing logic preserved as-is
"""

import json
import re


def parse_cosmos_json(raw_text: str, expected_type: str = "object") -> dict | list:
    """Parse JSON from raw Cosmos Reason2 output using a 7-step fallback strategy.

    Attempts multiple parsing strategies in order, returning the first success.
    Never raises — returns an empty dict or list on total failure.

    Args:
        raw_text: Raw text output from the model.
        expected_type: Either "object" (dict) or "array" (list).

    Returns:
        Parsed dict or list, or empty container on failure.
    """
    strategies = [
        _try_direct_parse,
        _try_after_think_tags,
        _try_strip_code_fence,
        _try_remove_trailing_commas,
        _try_regex_extract,
        _try_close_truncated,
    ]
    for strategy in strategies:
        result = strategy(raw_text, expected_type)
        if result is not None:
            return result
    return {} if expected_type == "object" else []


def split_reasoning(text: str) -> tuple[str, str]:
    """Split a ``<think>...</think>answer`` string into (thinking, answer).

    Args:
        text: Raw model output that may contain ``<think>`` tags.

    Returns:
        Tuple of (chain_of_thought, answer). If no think tags are found,
        chain_of_thought is an empty string and answer is the full text.
    """
    pattern = r"<think>(.*?)</think>(.*)"
    match = re.search(pattern, text, re.DOTALL)
    if match:
        return match.group(1).strip(), match.group(2).strip()
    return "", text.strip()


def _try_direct_parse(raw: str, expected_type: str) -> dict | list | None:
    """Attempt a straight ``json.loads`` parse."""
    try:
        result = json.loads(raw)
        if expected_type == "object" and isinstance(result, dict):
            return result
        if expected_type == "array" and isinstance(result, list):
            return result
        if isinstance(result, (dict, list)):
            return result
    except (json.JSONDecodeError, ValueError):
        return None
    return None


def _try_after_think_tags(raw: str, expected_type: str) -> dict | list | None:
    """Parse only the text after ``</think>`` tags."""
    if "</think>" in raw:
        _, after = split_reasoning(raw)
        return _try_direct_parse(after, expected_type)
    return None


def _try_strip_code_fence(raw: str, expected_type: str) -> dict | list | None:
    """Extract and parse JSON from within a markdown code fence."""
    pattern = r"```(?:json)?\s*\n?(.*?)\n?```"
    match = re.search(pattern, raw, re.DOTALL)
    if match:
        return _try_direct_parse(match.group(1).strip(), expected_type)
    return None


def _try_remove_trailing_commas(raw: str, expected_type: str) -> dict | list | None:
    """Strip trailing commas before closing braces/brackets and retry parsing."""
    if expected_type == "array":
        match = re.search(r"\[.*\]", raw, re.DOTALL)
    else:
        match = re.search(r"\{.*\}", raw, re.DOTALL)
    if not match:
        return None
    block = match.group()
    cleaned = re.sub(r",\s*}", "}", block)
    cleaned = re.sub(r",\s*\]", "]", cleaned)
    if cleaned != block:
        return _try_direct_parse(cleaned, expected_type)
    return None


def _try_regex_extract(raw: str, expected_type: str) -> dict | list | None:
    """Extract the outermost JSON object or array via regex and parse it."""
    if expected_type == "array":
        match = re.search(r"\[.*\]", raw, re.DOTALL)
    else:
        match = re.search(r"\{.*\}", raw, re.DOTALL)
    if match:
        return _try_direct_parse(match.group(), expected_type)
    return None


def _try_close_truncated(raw: str, expected_type: str) -> dict | list | None:
    """Attempt to repair and parse truncated JSON by closing open brackets/strings."""
    if expected_type == "array":
        start_match = re.search(r"\[", raw)
    else:
        start_match = re.search(r"\{", raw)
    if not start_match:
        return None
    fragment = raw[start_match.start() :]
    if fragment.count('"') % 2 == 1:
        fragment += '"'
    open_stack: list[str] = []
    in_string = False
    escape_next = False
    for ch in fragment:
        if escape_next:
            escape_next = False
            continue
        if ch == "\\":
            escape_next = True
            continue
        if ch == '"':
            in_string = not in_string
            continue
        if in_string:
            continue
        if ch in ("{", "["):
            open_stack.append("}" if ch == "{" else "]")
        elif ch in ("}", "]") and open_stack and open_stack[-1] == ch:
            open_stack.pop()
    fragment += "".join(reversed(open_stack))
    fragment = re.sub(r",\s*}", "}", fragment)
    fragment = re.sub(r",\s*\]", "]", fragment)
    return _try_direct_parse(fragment, expected_type)


def _extract_field(text: str, field_name: str) -> str | None:
    """Extract a single-line field value from plain-text model output.

    Looks for patterns like ``field_name: value`` (case-insensitive).

    Args:
        text: Plain text to search within.
        field_name: Name of the field to locate.

    Returns:
        Stripped field value string, or ``None`` if not found.
    """
    pattern = rf"{field_name}:\s*(.+?)(?:\n|$)"
    match = re.search(pattern, text, re.IGNORECASE)
    return match.group(1).strip() if match else None
