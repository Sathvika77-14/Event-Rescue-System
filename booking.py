import re
from urllib.parse import quote

DEFAULT_COUNTRY_CODE = "91"


def clean_phone(phone):
    digits = re.sub(r"\D", "", phone or "").lstrip("0")
    if not digits:
        return ""
    if len(digits) == 10:
        return DEFAULT_COUNTRY_CODE + digits
    return digits


def wa_link(phone, text):
    number = clean_phone(phone)
    if not number:
        return None
    return f"https://wa.me/{number}?text={quote(text)}"


def booking_message(organizer, vendor, item_name, event_name, date_text, time_text,
                    guests, budget, notes):
    lines = [
        f"Hello {vendor},",
        "",
        f'I would like to check your availability for "{item_name}" at my event "{event_name}".',
        f"Date: {date_text}",
        f"Time: {time_text}",
        f"Number of guests: {guests}",
    ]
    if budget:
        lines.append(f"Budget: {budget}")
    if notes:
        lines.append(f"Notes: {notes}")
    lines += ["", "Could you please confirm availability and share a quote?", f"Thank you, {organizer}"]
    return "\n".join(lines)