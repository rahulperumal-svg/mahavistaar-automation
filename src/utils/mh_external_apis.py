"""Check the service results exposed in MahaVistaar's browser event stream."""

import json
import math
import re
from dataclasses import dataclass
from datetime import date


SERVICE_TOOLS = {
    "weather": "weather_forecast",
    "mandi": "mandi_prices",
    "officer": "contact_agricultural_staff",
    "kvk": "agri_services",
    "warehouse": "agri_services",
    "soil_lab": "agri_services",
}
SERVICE_CATEGORIES = {
    "kvk": {"kvk"},
    "warehouse": {"warehouse", "warehouses"},
    "soil_lab": {"soil_lab"},
}
DISTRICT_NAMES = {
    "Nashik": ("nashik", "nasik", "नाशिक", "नासिक"),
    "Yavatmal": ("yavatmal", "yeotmal", "यवतमाळ", "यवतमाल"),
}
ONION_NAMES = ("onion", "कांदा", "कांद्य", "कांदे", "प्याज", "प्याज़")
MARKET_NAMES = ("lasalgaon", "lasal gaon", "लासलगाव", "लासलगांव", "लासलगाँव")
VERIFIED_NO_DATA = "Verified (no data)"
WORDS = {
    "en": {"the", "is", "are", "and", "with", "for", "in", "near", "there", "you"},
    "hi": {"है", "हैं", "में", "के", "की", "का", "लिए", "पास", "दूरी", "और", "से", "आज", "यहाँ"},
    "mr": {"आहे", "आहेत", "आहे.", "आहेत.", "आणि", "साठी", "आढळले", "पासून", "अंतरावर", "दूर", "येथे", "मध्ये", "आपल्याला", "जवळ"},
}


@dataclass(frozen=True)
class ServiceCheck:
    status: str
    evidence: str
    issue: str = ""


def _decode_result(value):
    if isinstance(value, str):
        try:
            return json.loads(value)
        except ValueError:
            return value
    return value


def _json_object(value):
    value = _decode_result(value)
    return value if isinstance(value, dict) else {}


def _stream_events(stream):
    for line in stream.splitlines():
        if line.startswith("data:"):
            event = _json_object(line[5:].strip())
            if event:
                yield event


def _contains(text, terms):
    text = " ".join(str(text or "").casefold().split())
    return any(term in text for term in terms)


def _number(value, minimum=None):
    return (
        type(value) in (int, float) and math.isfinite(value)
        and (minimum is None or value >= minimum)
    )


def _has_fields(row, *fields):
    return isinstance(row, dict) and all(str(row.get(field) or "").strip() for field in fields)


def _mandi_date(value):
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def _records(payload, field):
    rows = payload.get(field)
    return [row for row in rows if isinstance(row, dict)] if isinstance(rows, list) else []


def _validate_records(payload, topic, district, today):
    """Return report evidence for a matching usable result, or an empty string."""
    if topic == "weather":
        if not _contains(payload.get("location"), DISTRICT_NAMES[district]):
            return ""
        for row in _records(payload, "days"):
            if _mandi_date(row.get("date")) == today and all(
                _number(row.get(field)) for field in ("tempMinC", "tempMaxC", "rainMm")
            ):
                return f"Forecast date {today.isoformat()} IST with min/max temperature and rainfall"
        return ""

    if topic == "mandi":
        if payload.get("requestedFound") is not True:
            return ""
        for row in _records(payload, "items"):
            price_date = _mandi_date(row.get("date"))
            if (
                price_date and price_date <= today and _number(row.get("modalPrice"), 0.01)
                and _contains(row.get("crop"), ONION_NAMES)
                and _contains(row.get("market"), MARKET_NAMES)
                and _contains(payload.get("unit"), ("quintal", "क्विंटल", "क्विंटल"))
            ):
                return f"Onion price dated {price_date.isoformat()} at Lasalgaon APMC"
        return ""

    if topic == "officer":
        for row in _records(payload, "officers"):
            if _has_fields(row, "name", "role") and _contains(row.get("district"), DISTRICT_NAMES[district]):
                return f"Named agriculture staff record with a role in {district}"
        return ""

    category = payload.get("category")
    if not isinstance(category, str) or category not in SERVICE_CATEGORIES[topic]:
        return ""
    matches = [
        centre for centre in _records(payload, "centres")
        if _has_fields(centre, "name")
        and any(_has_fields(centre, key) for key in ("address", "village", "taluka", "district"))
        and _number(centre.get("distanceKm"), 0)
    ]
    return f"{len(matches)} named facilities with location and distance" if matches else ""


def _in_language(narrative, language):
    tokens = re.findall(r"[a-z]+|[\u0900-\u0963\u0970-\u097F]+", narrative.casefold())
    scores = {key: sum(token in words for token in tokens) for key, words in WORDS.items()}
    return scores[language] > max(count for key, count in scores.items() if key != language)


def _reports_no_local_data(result, topic, district):
    """Recognize an explicit empty lookup or usable officer records from other districts."""
    if isinstance(result, str):
        return topic == "officer" and result.strip().casefold().rstrip(".") == "no officer details found for this location"
    if not isinstance(result, dict) or result.get("status") != "ok":
        return False

    if topic == "weather":
        return _contains(result.get("location"), DISTRICT_NAMES[district]) and result.get("days") == []
    if topic == "mandi":
        return result.get("requestedFound") is False and isinstance(result.get("items"), list)
    if topic == "officer":
        officers = result.get("officers")
        return isinstance(officers, list) and all(
            _has_fields(row, "name", "role", "district")
            and not _contains(row["district"], DISTRICT_NAMES[district])
            for row in officers
        )
    category = result.get("category")
    return isinstance(category, str) and category in SERVICE_CATEGORIES[topic] and result.get("centres") == []


def check_service_reply(stream, answer, topic, district, language, today):
    """Verify successful location lookups, including verified responses with no local data."""
    expected_tool = SERVICE_TOOLS[topic]
    events = list(_stream_events(stream))
    calls = {
        event.get("toolCallId"): event.get("toolCallName")
        for event in events if event.get("type") == "TOOL_CALL_START"
    }
    results = [
        _decode_result(event.get("content"))
        for event in events
        if event.get("type") == "TOOL_CALL_RESULT" and calls.get(event.get("toolCallId")) == expected_tool
    ]
    if not any(event.get("type") == "RUN_FINISHED" for event in events):
        return ServiceCheck("Unverified", expected_tool, "The chat event stream did not report a completed run.")
    if not results:
        tools = ", ".join(sorted({name for name in calls.values() if isinstance(name, str)}))
        return ServiceCheck("Unverified", f"Tools observed: {tools or 'none'}", f"No result was observed for {expected_tool}.")

    detail = next(
        (evidence for payload in results if isinstance(payload, dict) and payload.get("status") == "ok"
         if (evidence := _validate_records(payload, topic, district, today))),
        "",
    )
    no_data = not detail and any(_reports_no_local_data(result, topic, district) for result in results)
    if no_data:
        detail = f"The lookup completed and had no matching data for {district}"
    elif not detail:
        statuses = ", ".join(
            str(result.get("status", "unknown")) if isinstance(result, dict) else "unrecognized response"
            for result in results
        )
        return ServiceCheck("Unverified", f"{expected_tool} reported {statuses}", "The service did not return usable data or confirm an empty lookup.")

    transaction_observed = any(
        event.get("type") == "CUSTOM" and event.get("name") == "beckn_external_api"
        and _json_object(event.get("value")).get("transaction_ids")
        for event in events
    )
    if not transaction_observed:
        return ServiceCheck("Unverified", f"{expected_tool} returned {detail}", "No external-service transaction was visible for this chat run.")

    evidence = f"{expected_tool} | External transaction observed | {detail}"
    if no_data:
        return ServiceCheck(VERIFIED_NO_DATA, evidence)

    narrative = "".join(
        str(event.get("delta", "")) for event in events if event.get("type") == "TEXT_MESSAGE_CONTENT"
    )
    if not _in_language(narrative, language):
        return ServiceCheck("Verified", evidence, f"The chatbot narrative did not match the requested {language.upper()} language.")
    if not _contains(answer, MARKET_NAMES if topic == "mandi" else DISTRICT_NAMES[district]):
        return ServiceCheck("Verified", evidence, "The displayed answer did not name the requested market or district.")
    return ServiceCheck("Verified", evidence)
