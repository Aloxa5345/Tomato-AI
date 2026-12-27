"""
Guardrails:
 1. PII redaction  — phone, email, Aadhaar (12-digit), PAN (AAAAA9999A) patterns
 2. Blocked-topic  — keyword/phrase check against team policy
 3. JSON-schema output validation with one automatic repair retry
"""
import re
import json
from typing import Optional

# ── PII patterns ──────────────────────────────────────────────────────────────
_PHONE_RE    = re.compile(r'(?<!\d)(\+?91[\s\-]?)?[6-9]\d{4}[\s\-]?\d{5}(?!\d)')
_EMAIL_RE    = re.compile(r'[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}')
_AADHAAR_RE  = re.compile(r'\b\d{4}[\s\-]?\d{4}[\s\-]?\d{4}\b')
_PAN_RE      = re.compile(r'\b[A-Z]{5}[0-9]{4}[A-Z]\b')


def redact_pii(text: str) -> tuple[str, bool]:
    """Return (redacted_text, pii_found)."""
    original = text
    text = _PHONE_RE.sub('[PHONE_REDACTED]', text)
    text = _EMAIL_RE.sub('[EMAIL_REDACTED]', text)
    text = _AADHAAR_RE.sub('[AADHAAR_REDACTED]', text)
    text = _PAN_RE.sub('[PAN_REDACTED]', text)
    return text, text != original


def check_blocked_topics(text: str, blocked_topics: list[str]) -> Optional[str]:
    """Return the first matched blocked topic, or None."""
    lower = text.lower()
    for topic in blocked_topics:
        if topic.lower() in lower:
            return topic
    return None


def redact_messages(messages: list[dict]) -> tuple[list[dict], bool]:
    """Redact PII from all message content."""
    redacted = []
    any_pii = False
    for msg in messages:
        content = msg.get("content") or ""
        if isinstance(content, str):
            clean, found = redact_pii(content)
            any_pii = any_pii or found
            redacted.append({**msg, "content": clean})
        elif isinstance(content, list):
            # tool message with content parts
            new_parts = []
            for part in content:
                if isinstance(part, dict) and part.get("type") == "text":
                    clean, found = redact_pii(part["text"])
                    any_pii = any_pii or found
                    new_parts.append({**part, "text": clean})
                else:
                    new_parts.append(part)
            redacted.append({**msg, "content": new_parts})
        else:
            redacted.append(msg)
    return redacted, any_pii


def validate_json_schema(text: str, schema: dict) -> tuple[bool, Optional[str]]:
    """Validate text against JSON schema. Returns (valid, error_message)."""
    try:
        import jsonschema
        data = json.loads(text)
        jsonschema.validate(instance=data, schema=schema)
        return True, None
    except json.JSONDecodeError as e:
        return False, f"Invalid JSON: {e}"
    except Exception as e:
        return False, str(e)
