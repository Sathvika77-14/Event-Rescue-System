from orchestrator import run_rescue

scenarios = [
    ("1. CALM, no delay", "catering", 0, "Everything is on track, thanks!", 0, 0),
    ("2. PANIC, big delay", "catering", 40, "Ayyo catering still not coming!! enna pannuven", 2, 1),
    ("3. SMALL delay, calm", "photo", 15, "Photographer says he will be a bit late", 1, 0),
]

for title, ev_id, delay, msg, traffic, rain in scenarios:
    r = run_rescue(ev_id, delay, msg, traffic, rain)
    print("=" * 60)
    print(title)
    print("Path   :", " -> ".join(r["trace"]))
    print("Emotion:", r["emotion"], "| stress", r["stress"], f"({r['emotion_source']})")
    print("Risk   :", r["final_risk"], r["level"])
    if r.get("backups"):
        print("Backup :", r["backups"][0]["name"])
    print("Alert  :", r["alert"], f"[{r['alert_source']}]")