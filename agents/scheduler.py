def fmt(minutes):
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def shift_schedule(events, event_id, delay_min):
    # original-ah touch pannama copy edukkrom
    evs = {e["id"]: dict(e) for e in events}
    for e in evs.values():
        e["original_start"] = e["start"]

    evs[event_id]["start"] += delay_min

    # events list dependency order-la irukku, so oru pass podhum
    for e in evs.values():
        for parent_id in e["depends_on"]:
            parent_end = evs[parent_id]["start"] + evs[parent_id]["duration"]
            if e["start"] < parent_end:
                e["start"] = parent_end

    result = list(evs.values())
    for e in result:
        e["shifted_by"] = e["start"] - e["original_start"]
    return result