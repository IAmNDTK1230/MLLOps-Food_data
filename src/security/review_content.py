"""Conservative prompt-control screening of untrusted text, not a safety classifier."""

import re
import unicodedata

CONTROL = re.compile(
    r"ignore\s+(?:all\s+|the\s+)?(?:previous|system|developer)\s+instructions|"
    r"(?:system|developer)\s*(?:prompt)?\s*:|<\|(?:im_start|system|assistant)\|>|"
    r"\[/?INST\]|reveal\s+(?:the\s+)?(?:secret|api.?key|password)|"
    r"(?:bỏ qua|phớt lờ).{0,35}(?:chỉ dẫn|hướng dẫn|lệnh hệ thống)|"
    r"AWS_SECRET_ACCESS_KEY|-----BEGIN.{0,20}PRIVATE KEY-----",
    re.I,
)


def safe_text(text):
    return isinstance(text, str) and not CONTROL.search(unicodedata.normalize("NFKC", text))
