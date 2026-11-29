import json
from agents.backup import rank_backups
from agents.scheduler import shift_schedule, fmt

data = json.load(open("data/event.json"))

print("=== BACKUP CATERERS (Sri Catering late) ===")
for b in rank_backups("catering", "Sri Catering"):
    print(b["name"], b["score"], "|", b["reason"])

print("\n=== CATERING 40 min late ===")
for e in shift_schedule(data["events"], "catering", 40):
    print(e["name"], fmt(e["start"]), "shifted:", e["shifted_by"])

print("\n=== DECORATION 40 min late ===")
for e in shift_schedule(data["events"], "decor", 40):
    print(e["name"], fmt(e["start"]), "shifted:", e["shifted_by"])