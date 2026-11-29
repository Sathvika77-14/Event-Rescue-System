import json
from typing import TypedDict, List, Dict, Any
from langgraph.graph import StateGraph, END

from agents.emotion import analyze_emotion
from agents.risk import predict_delay_probability, risk_level
from agents.backup import rank_backups
from agents.scheduler import shift_schedule, fmt
from agents.notifier import build_alert


# 1. STATE: shared notebook used by all agents
class RescueState(TypedDict, total=False):
    # inputs
    event_id: str
    delay_min: int
    message: str
    traffic: int
    rain: int
    vendors: List[Dict[str, Any]]
    all_events: List[Dict[str, Any]]
    # filled by the nodes
    event: Dict[str, Any]
    vendor_info: Dict[str, Any]
    emotion: str
    stress: float
    emotion_source: str
    delay_prob: float
    final_risk: float
    level: str
    backups: List[Dict[str, Any]]
    new_schedule: List[Dict[str, Any]]
    alert: str
    alert_source: str
    trace: List[str]


def _t(state, name):
    return state.get("trace", []) + [name]


# 2. NODES
def load_context(state):
    events = state["all_events"]
    ev = next(e for e in events if e["id"] == state["event_id"])
    vendors = state.get("vendors") or json.load(open("data/vendors.json"))
    found = next(
        (v for v in vendors
         if v["name"].strip().lower() == ev["vendor"].strip().lower()),
        None,
    ) or {}
    vinfo = {
        "rating": found.get("rating") or 4.0,
        "distance_km": found.get("distance_km") or 5,
        "past_delay_rate": found.get("past_delay_rate", 0.1),
    }
    return {"event": ev, "vendor_info": vinfo, "trace": _t(state, "load_context")}


def emotion_node(state):
    res = analyze_emotion(state["message"])
    return {
        "emotion": res["emotion"],
        "stress": res["stress"],
        "emotion_source": res["source"],
        "trace": _t(state, "emotion"),
    }


def risk_node(state):
    v = state["vendor_info"]
    prob = predict_delay_probability(
        state["event"]["category"],
        v["rating"],
        v["distance_km"],
        state.get("traffic", 1),
        state.get("rain", 0),
        v["past_delay_rate"],
        state["delay_min"],
    )
    # high stress in the message slightly increases the risk
    final = round(min(prob + 0.15 * state["stress"], 1.0), 2)
    return {
        "delay_prob": prob,
        "final_risk": final,
        "level": risk_level(final),
        "trace": _t(state, "risk"),
    }


def backup_node(state):
    backups = rank_backups(
        state["event"]["category"],
        state["event"]["vendor"],
        vendors=state.get("vendors"),
    )
    return {"backups": backups, "trace": _t(state, "backup")}


def schedule_node(state):
    new = shift_schedule(state["all_events"], state["event_id"], state["delay_min"])
    return {"new_schedule": new, "trace": _t(state, "schedule")}


def notify_node(state):
    ev = state["event"]
    new_ev = next(e for e in state["new_schedule"] if e["id"] == ev["id"])
    top = state["backups"][0] if state["backups"] else None
    text, src = build_alert(
        ev["name"], state["delay_min"], state["level"], state["final_risk"],
        state["stress"], state["emotion"], top, fmt(new_ev["start"]),
    )
    return {"alert": text, "alert_source": src, "trace": _t(state, "notify")}


def log_ok_node(state):
    return {
        "alert": "✅ No action needed. The event is on track.",
        "alert_source": "-",
        "trace": _t(state, "log_ok"),
    }


# 3. CONDITIONAL EDGE: the path depends on the risk level
def route_after_risk(state):
    return "log_ok" if state["level"] == "LOW" else "backup"


# 4. GRAPH
def build_graph():
    g = StateGraph(RescueState)
    g.add_node("load_context", load_context)
    g.add_node("emotion", emotion_node)
    g.add_node("risk", risk_node)
    g.add_node("backup", backup_node)
    g.add_node("schedule", schedule_node)
    g.add_node("notify", notify_node)
    g.add_node("log_ok", log_ok_node)

    g.set_entry_point("load_context")
    g.add_edge("load_context", "emotion")
    g.add_edge("emotion", "risk")
    g.add_conditional_edges(
        "risk", route_after_risk, {"backup": "backup", "log_ok": "log_ok"}
    )
    g.add_edge("backup", "schedule")
    g.add_edge("schedule", "notify")
    g.add_edge("notify", END)
    g.add_edge("log_ok", END)
    return g.compile()


rescue_app = build_graph()


def run_rescue(event_id, delay_min, message, traffic=1, rain=0,
               events=None, vendors=None):
    if events is None:
        events = json.load(open("data/event.json"))["events"]
    return rescue_app.invoke({
        "event_id": event_id,
        "delay_min": delay_min,
        "message": message,
        "traffic": traffic,
        "rain": rain,
        "all_events": events,
        "vendors": vendors or [],
    })