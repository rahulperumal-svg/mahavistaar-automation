"""Assertions used by the MahaVistaar suite."""
import re

def clean(s): return re.sub(r"\s+"," ",(s or "")).strip()

def response_is_valid(question,response):
    assert response and clean(response), f"Empty response for {question!r}"
    assert clean(response).lower()!=clean(question).lower(), "Response only echoed the question"

def expected_keywords(expected):
    # Pull meaningful domain words from the expected result for a cheap deterministic check.
    stop={"should","be","displayed","correctly","successfully","user","application","response","the","and","with","for","from","that","this","is","are","to","of","a","an","in","on","not","without","or","when"}
    words=re.findall(r"[A-Za-z][A-Za-z0-9_-]{3,}",expected.lower())
    return [w for w in words if w not in stop][:12]
