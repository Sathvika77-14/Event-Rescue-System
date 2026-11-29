import base64
import os
import re
from typing import List

from dotenv import load_dotenv
from pydantic import BaseModel, Field

load_dotenv()

CATEGORIES = ["catering", "decor", "photography", "guests", "other"]

KEYWORDS = {
    "catering": ["cater", "lunch", "dinner", "breakfast", "food", "meal", "snack", "buffet", "refreshment"],
    "decor": ["decor", "stage", "flower", "setup", "set up", "lighting", "balloon"],
    "photography": ["photo", "video", "camera", "shoot"],
    "guests": ["guest", "arrival", "registration", "check-in", "check in", "welcome"],
}

LINE = re.compile(
    r"^\s*(\d{1,2})[:.](\d{2})\s*(am|pm)?"
    r"(?:\s*(?:-|–|to)\s*(\d{1,2})[:.](\d{2})\s*(am|pm)?)?"
    r"\s*[-–:)]?\s*(.+)$",
    re.I,
)
DUR = re.compile(r"\((\d+(?:\.\d+)?)\s*(hours?|hrs?|h|minutes?|mins?|m)\)", re.I)


def guess_category(text):
    t = text.lower()
    for cat, words in KEYWORDS.items():
        if any(w in t for w in words):
            return cat
    return "other"


def to_minutes(h, m, ampm=None):
    h, m = int(h), int(m)
    if ampm:
        ampm = ampm.lower()
        if ampm == "pm" and h < 12:
            h += 12
        if ampm == "am" and h == 12:
            h = 0
    if not (0 <= h < 24 and 0 <= m < 60):
        raise ValueError("Invalid time")
    return h * 60 + m


def hhmm_to_minutes(text):
    m = re.match(r"^\s*(\d{1,2})[:.](\d{2})\s*(am|pm)?\s*$", str(text), re.I)
    if not m:
        raise ValueError(f"Invalid time '{text}'. Use HH:MM, for example 09:30.")
    return to_minutes(m.group(1), m.group(2), m.group(3))


# ---------- rule-based reader (works offline) ----------
def _parse_lines(text):
    raw = []
    for line in text.splitlines():
        m = LINE.match(line)
        if not m:
            continue
        h, mi, ap, eh, emi, eap, rest = m.groups()
        try:
            start = to_minutes(h, mi, ap)
            end = to_minutes(eh, emi, eap or ap) if eh else None
        except ValueError:
            continue
        duration = None
        d = DUR.search(rest)
        if d:
            val, unit = float(d.group(1)), d.group(2).lower()
            duration = int(val * 60) if unit.startswith("h") else int(val)
            rest = (rest[:d.start()] + rest[d.end():]).strip()
        if end is not None and end > start:
            duration = end - start
        parts = re.split(r"\s+[-–]\s+|\s+by\s+|\s*vendor\s*:\s*", rest.strip(), maxsplit=1, flags=re.I)
        name = parts[0].strip(" -–:,")
        vendor = parts[1].strip() if len(parts) > 1 else ""
        if not name:
            continue
        raw.append({"name": name, "start": start, "duration": duration,
                    "vendor": vendor, "category": guess_category(name)})
    raw.sort(key=lambda x: x["start"])
    for i, e in enumerate(raw):
        if e["duration"] is None:
            if i + 1 < len(raw):
                e["duration"] = max(15, min(raw[i + 1]["start"] - e["start"], 240))
            else:
                e["duration"] = 60
    return raw


# ---------- Gemini reader (free text and pictures) ----------
class AgendaItem(BaseModel):
    name: str = Field(description="name of the agenda item")
    start_time: str = Field(description="24-hour start time as HH:MM")
    duration_min: int = Field(description="duration in minutes; estimate from the next item if not written")
    category: str = Field(description="one of: catering, decor, photography, guests, other")
    vendor: str = Field(description="vendor name if written, otherwise an empty string")


class AgendaResult(BaseModel):
    event_name: str = Field(description="event title if visible, otherwise an empty string")
    items: List[AgendaItem]


PROMPT = (
    "Extract the event agenda or schedule from the input. Return every scheduled item with its "
    "name, 24-hour start time (HH:MM), duration in minutes, category and vendor name if written. "
    "Category must be one of: catering, decor, photography, guests, other. Use English only."
)


def _llm():
    from langchain_google_genai import ChatGoogleGenerativeAI
    llm = ChatGoogleGenerativeAI(model="gemini-2.5-flash", temperature=0)
    return llm.with_structured_output(AgendaResult)


def _from_llm(res):
    items = []
    for it in res.items:
        try:
            start = hhmm_to_minutes(it.start_time)
        except ValueError:
            continue
        cat = it.category.lower().strip()
        if cat not in CATEGORIES:
            cat = guess_category(it.name)
        items.append({"name": it.name, "start": start, "duration": max(5, int(it.duration_min)),
                      "vendor": it.vendor, "category": cat})
    if not items:
        raise ValueError("No agenda items were found. Try a clearer picture or type the agenda as text.")
    items.sort(key=lambda x: x["start"])
    return {"event_name": res.event_name, "items": items, "source": "AI reader (Gemini)"}


def parse_agenda_text(text):
    raw = _parse_lines(text)
    if len(raw) >= 2:
        return {"event_name": "", "items": raw, "source": "Rule-based reader"}
    if not os.getenv("GOOGLE_API_KEY"):
        raise ValueError(
            "Could not find agenda lines. Use one item per line, for example: "
            "08:00 Hall Decoration (2 hrs) - Vendor Name"
        )
    return _from_llm(_llm().invoke(PROMPT + "\n\nAgenda text:\n" + text))


def parse_agenda_image(data, mime="image/png"):
    if not os.getenv("GOOGLE_API_KEY"):
        raise RuntimeError("Reading a picture needs a Gemini API key in the .env file. "
                           "You can also type the agenda as text.")
    from langchain_core.messages import HumanMessage
    b64 = base64.b64encode(data).decode()
    msg = HumanMessage(content=[
        {"type": "text", "text": PROMPT},
        {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{b64}"}},
    ])
    return _from_llm(_llm().invoke([msg]))


# ---------- final event list used by the agents ----------
def build_events(raw):
    items = sorted(raw, key=lambda x: x["start"])
    events, last = [], {}
    for i, it in enumerate(items, start=1):
        cat = it.get("category") if it.get("category") in CATEGORIES else "other"
        eid = f"e{i}"
        deps = []
        if cat in ("photography", "guests") and "decor" in last:
            deps.append(last["decor"])
        if cat == "catering" and "guests" in last:
            deps.append(last["guests"])
        vendor = (it.get("vendor") or "").strip()
        if not vendor:
            vendor = "-" if cat in ("guests", "other") else "Not assigned"
        events.append({"id": eid, "name": it["name"], "start": int(it["start"]),
                       "duration": int(it["duration"]), "depends_on": deps,
                       "vendor": vendor, "category": cat})
        last[cat] = eid
    return events