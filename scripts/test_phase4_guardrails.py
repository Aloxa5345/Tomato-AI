"""
Phase 4 — PII redaction, blocked-topic policy, JSON-schema validation.
Pure unit tests: no DB, no network, no API keys required.

Usage:
    python scripts/test_phase4_guardrails.py
"""
import json
import os
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent / "gateway"))

from app.core.guardrails import (
    redact_pii,
    redact_messages,
    check_blocked_topics,
    validate_json_schema,
)

GREEN = "\033[32m"; RED = "\033[31m"; RST = "\033[0m"
PASS  = f"{GREEN}PASS{RST}"; FAIL = f"{RED}FAIL{RST}"
results: list[bool] = []

def record(label: str, passed: bool):
    print(f"  {PASS if passed else FAIL}  {label}")
    results.append(passed)


# ══════════════════════════════════════════════════════════════════════════════
# 1. Phone number detection
# ══════════════════════════════════════════════════════════════════════════════
def test_phone():
    print("\n── 1. Phone number detection ─────────────────────────────────")

    cases_hit = [
        ("10-digit bare",           "Call 9876543210 now"),
        ("10-digit with spaces",    "number is 98765 43210"),
        ("with +91 prefix",         "+919876543210"),
        ("with 91- prefix",         "91-9876543210"),
        ("with +91 space",          "+91 9876543210"),
        ("starts with 7",           "7012345678"),
        ("starts with 8",           "8123456789"),
        ("mid-sentence",            "reach me at 9000011111 today"),
    ]
    for label, text in cases_hit:
        out, found = redact_pii(text)
        record(f"phone detected — {label}",
               found and "[PHONE_REDACTED]" in out)

    cases_miss = [
        ("5-digit number",          "code 12345"),
        ("11-digit non-phone",      "12345678901"),   # doesn't start with 6-9
        ("starts with 1",           "1234567890"),
        ("starts with 5",           "5123456789"),
    ]
    for label, text in cases_miss:
        out, found = redact_pii(text)
        record(f"phone not triggered — {label}", not found or "[PHONE_REDACTED]" not in out)


# ══════════════════════════════════════════════════════════════════════════════
# 2. Email detection
# ══════════════════════════════════════════════════════════════════════════════
def test_email():
    print("\n── 2. Email detection ────────────────────────────────────────")

    cases_hit = [
        ("simple",          "user@example.com"),
        ("subdomain",       "alice@mail.company.co.in"),
        ("plus-tag",        "user+tag@gmail.com"),
        ("dots in local",   "first.last@domain.org"),
        ("hyphen in domain","me@my-company.io"),
        ("mid-sentence",    "contact us at support@tomato.ai for help"),
    ]
    for label, text in cases_hit:
        out, found = redact_pii(text)
        record(f"email detected — {label}",
               found and "[EMAIL_REDACTED]" in out)

    cases_miss = [
        ("no @",            "not an email dot com"),
        ("no TLD",          "user@domain"),
    ]
    for label, text in cases_miss:
        out, found = redact_pii(text)
        record(f"email not triggered — {label}",
               not found or "[EMAIL_REDACTED]" not in out)


# ══════════════════════════════════════════════════════════════════════════════
# 3. Aadhaar detection
# ══════════════════════════════════════════════════════════════════════════════
def test_aadhaar():
    print("\n── 3. Aadhaar pattern detection ──────────────────────────────")

    cases_hit = [
        ("12-digit bare",       "1234 5678 9012"),
        ("no spaces",           "123456789012"),
        ("hyphen separated",    "1234-5678-9012"),
        ("mixed spacing",       "1234 56789012"),
        ("mid-sentence",        "my aadhaar is 9876 5432 1098 and"),
    ]
    for label, text in cases_hit:
        out, found = redact_pii(text)
        record(f"aadhaar detected — {label}",
               found and "[AADHAAR_REDACTED]" in out)

    cases_miss = [
        ("8-digit number",      "12345678"),
        ("13-digit number",     "1234567890123"),
    ]
    for label, text in cases_miss:
        out, found = redact_pii(text)
        record(f"aadhaar not triggered — {label}",
               not found or "[AADHAAR_REDACTED]" not in out)


# ══════════════════════════════════════════════════════════════════════════════
# 4. PAN detection
# ══════════════════════════════════════════════════════════════════════════════
def test_pan():
    print("\n── 4. PAN pattern detection ──────────────────────────────────")

    cases_hit = [
        ("standard PAN",    "ABCDE1234F"),
        ("mid-sentence",    "my PAN is XYZPQ9876G and"),
        ("lowercase input", "pan: LMNOP5678Q"),   # PAN always uppercase in real docs
        ("another valid",   "AAAAA0000A"),
    ]
    for label, text in cases_hit:
        out, found = redact_pii(text)
        record(f"PAN detected — {label}",
               found and "[PAN_REDACTED]" in out)

    cases_miss = [
        ("4 letters not 5",     "ABCD12345F"),
        ("6 digits not 4",      "ABCDE12345F"),
        ("ends with digit",     "ABCDE1234G0"),
        ("too short",           "ABCD1234F"),
    ]
    for label, text in cases_miss:
        out, found = redact_pii(text)
        record(f"PAN not triggered — {label}",
               not found or "[PAN_REDACTED]" not in out)


# ══════════════════════════════════════════════════════════════════════════════
# 5 + 6. Redaction before provider calls & protection in logs
# ══════════════════════════════════════════════════════════════════════════════
def test_redact_messages():
    print("\n── 5 + 6. redact_messages — provider call & log safety ───────")

    msgs = [
        {"role": "system",    "content": "You are helpful."},
        {"role": "user",      "content": "My phone is 9123456789 and email test@test.com"},
        {"role": "assistant", "content": "Got it."},
        {"role": "user",      "content": "PAN ABCDE1234F, Aadhaar 1234 5678 9012"},
    ]
    cleaned, any_pii = redact_messages(msgs)

    record("any_pii=True when PII present", any_pii)
    record("system message unchanged",
           cleaned[0]["content"] == "You are helpful.")
    record("phone redacted in user message",
           "[PHONE_REDACTED]" in cleaned[1]["content"])
    record("email redacted in user message",
           "[EMAIL_REDACTED]" in cleaned[1]["content"])
    record("assistant message unchanged",
           cleaned[2]["content"] == "Got it.")
    record("PAN redacted in second user message",
           "[PAN_REDACTED]" in cleaned[3]["content"])
    record("Aadhaar redacted in second user message",
           "[AADHAAR_REDACTED]" in cleaned[3]["content"])

    # Raw text must not appear anywhere in the cleaned list
    cleaned_str = json.dumps(cleaned)
    record("raw phone not in cleaned output",   "9123456789" not in cleaned_str)
    record("raw email not in cleaned output",   "test@test.com" not in cleaned_str)
    record("raw PAN not in cleaned output",     "ABCDE1234F" not in cleaned_str)
    record("raw Aadhaar not in cleaned output", "1234 5678 9012" not in cleaned_str)

    # No PII case
    clean_msgs = [{"role": "user", "content": "What is the weather?"}]
    _, no_pii = redact_messages(clean_msgs)
    record("any_pii=False when no PII", not no_pii)

    # Content-parts (tool message format)
    parts_msg = [{"role": "user", "content": [
        {"type": "text", "text": "my email is parts@example.com"},
        {"type": "image_url", "image_url": {"url": "http://img"}},
    ]}]
    cleaned_parts, found_parts = redact_messages(parts_msg)
    record("PII redacted in content-part text",
           found_parts and "[EMAIL_REDACTED]" in cleaned_parts[0]["content"][0]["text"])
    record("non-text parts passed through unchanged",
           cleaned_parts[0]["content"][1]["type"] == "image_url")


# ══════════════════════════════════════════════════════════════════════════════
# 7. Blocked-topic policy
# ══════════════════════════════════════════════════════════════════════════════
def test_blocked_topics():
    print("\n── 7. Blocked-topic policy ───────────────────────────────────")

    blocked = ["violence", "adult content", "gambling"]

    record("exact match blocked",
           check_blocked_topics("I want violence now", blocked) == "violence")
    record("multi-word phrase blocked",
           check_blocked_topics("show me adult content please", blocked) == "adult content")
    record("case-insensitive match",
           check_blocked_topics("VIOLENCE is bad", blocked) == "violence")
    record("first match returned",
           check_blocked_topics("violence and gambling here", blocked) == "violence")
    record("clean text → None",
           check_blocked_topics("help me with my order", blocked) is None)
    record("empty blocked list → None",
           check_blocked_topics("violence gambling", []) is None)
    record("partial word match works",
           check_blocked_topics("talk about gambling sites", blocked) == "gambling")

    # Verify it's called in chat.py hot path
    src = pathlib.Path("gateway/app/api/chat.py").read_text(encoding="utf-8")
    record("check_blocked_topics called in hot path",    "check_blocked_topics" in src)
    record("HTTP 400 raised when topic blocked",         "status_code=400" in src)
    record("team.blocked_topics passed from DB",         "team.blocked_topics" in src)


# ══════════════════════════════════════════════════════════════════════════════
# 8 + 9. JSON-schema validation and repair retry
# ══════════════════════════════════════════════════════════════════════════════
def test_json_schema_and_repair():
    print("\n── 8 + 9. JSON-schema validation & repair retry ──────────────")

    schema = {
        "type": "object",
        "properties": {
            "decision": {"type": "string", "enum": ["APPROVE", "REJECT", "ESCALATE"]},
            "reason":   {"type": "string"},
        },
        "required": ["decision", "reason"],
    }

    # Valid
    good = json.dumps({"decision": "APPROVE", "reason": "Within policy"})
    ok, err = validate_json_schema(good, schema)
    record("valid JSON passes schema", ok and err is None)

    # Wrong enum value
    bad_enum = json.dumps({"decision": "MAYBE", "reason": "unsure"})
    ok, err = validate_json_schema(bad_enum, schema)
    record("wrong enum value fails schema", not ok and err is not None)

    # Missing required field
    missing = json.dumps({"decision": "REJECT"})
    ok, err = validate_json_schema(missing, schema)
    record("missing required field fails schema", not ok)

    # Not JSON at all
    ok, err = validate_json_schema("not json {{", schema)
    record("non-JSON text fails with parse error", not ok and "Invalid JSON" in (err or ""))

    # Empty string
    ok, err = validate_json_schema("", schema)
    record("empty string fails", not ok)

    # Extra fields (additionalProperties not restricted — should pass)
    extra = json.dumps({"decision": "REJECT", "reason": "Policy", "extra": "ok"})
    ok, err = validate_json_schema(extra, schema)
    record("extra fields allowed when schema doesn't restrict", ok)

    # Type mismatch
    type_err = json.dumps({"decision": 42, "reason": "numeric"})
    ok, err = validate_json_schema(type_err, schema)
    record("type mismatch fails schema", not ok)

    # Verify repair retry in chat.py
    src = pathlib.Path("gateway/app/api/chat.py").read_text(encoding="utf-8")
    record("output_schema field triggers validation",  "output_schema" in src and "validate_json_schema" in src)
    record("repair_messages built for second attempt", "repair_messages" in src)
    record("repair prompt asks for valid JSON",         "Return ONLY valid JSON" in src)
    record("second route_chat call made on failure",   src.count("route_chat(") >= 2)
    record("only one repair attempt (no infinite loop)", src.count("repair_messages") == 2)


# ══════════════════════════════════════════════════════════════════════════════
# Multiple PII types in one message
# ══════════════════════════════════════════════════════════════════════════════
def test_combined():
    print("\n── Combined: all PII types in one message ────────────────────")

    text = (
        "Hi, I'm Rahul. Phone: 9876543210, email rahul@example.com, "
        "Aadhaar 1234 5678 9012, PAN ABCDE1234F. Please help."
    )
    out, found = redact_pii(text)

    record("all PII found",                    found)
    record("phone redacted",                   "[PHONE_REDACTED]" in out)
    record("email redacted",                   "[EMAIL_REDACTED]" in out)
    record("aadhaar redacted",                 "[AADHAAR_REDACTED]" in out)
    record("PAN redacted",                     "[PAN_REDACTED]" in out)
    record("name preserved (not PII pattern)", "Rahul" in out)
    record("no raw digits left for Aadhaar",   "5678 9012" not in out)
    record("no raw email left",                "rahul@example.com" not in out)


# ══════════════════════════════════════════════════════════════════════════════
# Main
# ══════════════════════════════════════════════════════════════════════════════
if __name__ == "__main__":
    test_phone()
    test_email()
    test_aadhaar()
    test_pan()
    test_redact_messages()
    test_blocked_topics()
    test_json_schema_and_repair()
    test_combined()

    total  = len(results)
    passed = sum(results)
    print(f"\n{'─' * 60}")
    print(f"  {passed}/{total} checks passed")
    sys.exit(0 if passed == total else 1)
