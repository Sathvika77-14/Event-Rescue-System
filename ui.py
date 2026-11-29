import html
from datetime import datetime

import streamlit as st
from agents.scheduler import fmt

_CSS = """
@import url('https://fonts.googleapis.com/css2?family=Poppins:wght@400;500;600;700&display=swap');
:root{--ink:#1f1b3a;--muted:#6b6890;--brand:#6d5dfc;--card:rgba(255,255,255,.80);--line:rgba(109,93,252,.14);}
.stApp,.stApp p,.stApp label,.stApp li,.stApp h1,.stApp h2,.stApp h3,.stApp h4,
.stApp input,.stApp textarea,.stApp button{font-family:'Poppins',sans-serif;}
.stApp{background:linear-gradient(135deg,#fde2f3 0%,#e0f2fe 38%,#ede9fe 66%,#d1fae5 100%);
  background-attachment:fixed;color:var(--ink);}
[data-testid="stAppViewContainer"],[data-testid="stMain"],[data-testid="stHeader"]{background:transparent;}
[data-testid="stToolbar"],[data-testid="stDecoration"],footer{display:none !important;}
section[data-testid="stSidebar"]{background:rgba(255,255,255,.62);backdrop-filter:blur(14px);
  border-right:1px solid var(--line);}
.block-container,[data-testid="stMainBlockContainer"]{position:relative;z-index:2;}
[class*="st-key-card_"]{background:var(--card);border:1px solid var(--line);border-radius:20px;
  padding:1.1rem 1.3rem;margin-bottom:.9rem;box-shadow:0 8px 30px rgba(109,93,252,.10);
  backdrop-filter:blur(10px);}
[data-testid="stMetric"]{background:var(--card);border-radius:14px;padding:10px 14px;border:1px solid var(--line);}
.stApp button[kind="primary"],.stApp button[data-testid="stBaseButton-primary"]{
  background:linear-gradient(135deg,#6d5dfc,#a78bfa);border:none;color:#fff;border-radius:12px;
  font-weight:600;box-shadow:0 6px 18px rgba(109,93,252,.30);}
.stApp button[data-testid="stBaseButton-secondary"],.stApp [data-testid="stBaseLinkButton-secondary"]{
  border-radius:12px;border:1px solid var(--line);background:rgba(255,255,255,.85);}
.stApp [data-baseweb="input"],.stApp [data-baseweb="textarea"],.stApp [data-baseweb="select"]>div{
  border-radius:12px;background:rgba(255,255,255,.92);}
.hero{background:linear-gradient(120deg,#6d5dfc 0%,#a78bfa 55%,#f0abfc 100%);color:#fff;border-radius:24px;
  padding:26px 30px;margin-bottom:18px;box-shadow:0 14px 40px rgba(109,93,252,.25);}
.hero-title{font-size:30px;font-weight:700;line-height:1.2;color:#fff;}
.hero-sub{margin-top:6px;color:rgba(255,255,255,.92);font-size:15px;}
.chip{display:inline-block;margin:12px 8px 0 0;padding:5px 13px;border-radius:999px;
  background:rgba(255,255,255,.22);font-size:13px;font-weight:500;}
.livepill{display:inline-block;margin-bottom:10px;padding:3px 11px;border-radius:999px;background:#fff;
  color:#e11d48;font-size:12px;font-weight:700;animation:pulse 1.6s infinite;}
@keyframes pulse{0%{opacity:1}50%{opacity:.45}100%{opacity:1}}
.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:14px;margin:6px 0 18px;}
.kpi{background:var(--card);border:1px solid var(--line);border-radius:18px;padding:14px 18px;
  box-shadow:0 6px 20px rgba(109,93,252,.08);}
.kpi .v{font-size:26px;font-weight:700;color:var(--ink);}
.kpi .l{font-size:11px;letter-spacing:.08em;text-transform:uppercase;color:var(--muted);}
.badge{display:inline-block;margin:4px 6px 0 0;padding:3px 11px;border-radius:999px;font-size:12px;font-weight:600;}
.badge.ok{background:#d1fae5;color:#047857}.badge.warn{background:#fef3c7;color:#b45309}
.badge.bad{background:#ffe4e6;color:#be123c}.badge.info{background:#e0e7ff;color:#4338ca}
.badge.live{background:#fee2e2;color:#dc2626;animation:pulse 1.6s infinite}
.tl{display:flex;flex-direction:column;gap:12px;}
.tl-item{display:flex;gap:14px;background:var(--card);border:1px solid var(--line);border-left:5px solid #34d399;
  border-radius:16px;padding:14px 16px;box-shadow:0 6px 18px rgba(109,93,252,.08);}
.tl-item.shifted{border-left-color:#fb7185;background:rgba(255,241,242,.88);}
.tl-item.now{outline:2px solid #6d5dfc;}
.tl-time{min-width:74px;font-size:20px;font-weight:700;color:var(--ink);}
.tl-time small{display:block;font-size:11px;font-weight:500;color:#be123c;text-decoration:line-through;}
.tl-name{font-weight:600;font-size:16px;color:var(--ink);}
.tl-meta{font-size:13px;color:var(--muted);}
.vcard{background:var(--card);border:1px solid var(--line);border-radius:18px;padding:14px 16px;margin-bottom:8px;
  min-height:170px;box-shadow:0 6px 18px rgba(109,93,252,.08);}
.vtop{display:flex;justify-content:space-between;gap:8px;align-items:flex-start;}
.vname{font-weight:700;font-size:16px;color:var(--ink);}
.match{background:linear-gradient(135deg,#6d5dfc,#a78bfa);color:#fff;border-radius:999px;padding:2px 10px;
  font-size:11px;font-weight:600;white-space:nowrap;}
.vmeta{font-size:13px;color:var(--muted);margin-top:4px;}
.notice{background:#fff7ed;border:1px solid #fed7aa;color:#9a3412;border-radius:16px;padding:12px 16px;
  margin-bottom:14px;font-size:14px;}
.avatar{width:64px;height:64px;border-radius:50%;background:linear-gradient(135deg,#6d5dfc,#f0abfc);color:#fff;
  display:flex;align-items:center;justify-content:center;font-weight:700;font-size:24px;flex-shrink:0;}
.avatar.sm{width:38px;height:38px;font-size:15px;}
.prow{display:flex;align-items:center;gap:16px;}
.pname{font-size:22px;font-weight:700;color:var(--ink);}
.psub{font-size:13px;color:var(--muted);}
.brand{display:flex;align-items:center;gap:10px;font-weight:700;font-size:18px;color:var(--ink);margin:4px 0 14px;}
.brand .logo{width:38px;height:38px;border-radius:12px;background:linear-gradient(135deg,#6d5dfc,#a78bfa);
  display:flex;align-items:center;justify-content:center;font-size:20px;}
.chipuser{display:flex;align-items:center;gap:10px;margin-top:18px;padding:10px 12px;border-radius:14px;
  background:rgba(255,255,255,.7);border:1px solid var(--line);}
.feat{display:flex;gap:14px;align-items:flex-start;background:var(--card);border:1px solid var(--line);
  border-radius:18px;padding:14px 16px;margin-bottom:12px;}
.feat .ic{font-size:24px;}.feat b{color:var(--ink);}
.feat span{display:block;font-size:13px;color:var(--muted);}
.bigtitle{font-size:40px;font-weight:700;line-height:1.15;color:var(--ink);margin:6px 0 10px;}
.bigsub{font-size:16px;color:var(--muted);margin-bottom:22px;}
.float,.float-emoji{position:fixed;z-index:0;pointer-events:none;animation:floaty 16s ease-in-out infinite;}
.float{opacity:.55;filter:blur(1.5px);}.float-emoji{font-size:34px;opacity:.7;}
.f1{width:220px;height:220px;border-radius:50%;background:#fbcfe8;top:6%;left:4%;}
.f2{width:150px;height:150px;border-radius:40px;background:#bae6fd;top:18%;right:6%;animation-delay:-4s;}
.f3{width:260px;height:260px;border-radius:50%;background:#ddd6fe;bottom:8%;left:12%;animation-delay:-8s;}
.f4{width:120px;height:120px;border-radius:30px;background:#bbf7d0;bottom:18%;right:10%;animation-delay:-2s;}
.f5{width:90px;height:90px;border-radius:50%;background:#fde68a;top:55%;left:48%;animation-delay:-6s;}
.e1{top:12%;left:30%;}.e2{top:70%;right:28%;animation-delay:-5s;}.e3{top:40%;left:3%;animation-delay:-9s;}
@keyframes floaty{0%{transform:translate(0,0) rotate(0deg) scale(1);}
  50%{transform:translate(28px,-42px) rotate(8deg) scale(1.07);}100%{transform:translate(0,0) rotate(0deg) scale(1);}}
"""

_FLOATS = (
    '<div class="float f1"></div><div class="float f2"></div><div class="float f3"></div>'
    '<div class="float f4"></div><div class="float f5"></div>'
    '<div class="float-emoji e1">🎈</div><div class="float-emoji e2">✨</div><div class="float-emoji e3">🌸</div>'
)


def esc(x):
    return html.escape("" if x is None else str(x))


def apply_theme(public=False):
    if public:
        extra = ".block-container,[data-testid='stMainBlockContainer']{max-width:760px;padding-top:1.4rem;}"
    else:
        extra = ".block-container,[data-testid='stMainBlockContainer']{max-width:1250px;padding-top:2rem;}"
    st.markdown(f"<style>{_CSS}{extra}</style>{_FLOATS}", unsafe_allow_html=True)


def card(key):
    return st.container(key=f"card_{key}")


# ---------- date helpers ----------
def pretty_date(iso):
    try:
        return datetime.strptime(str(iso)[:10], "%Y-%m-%d").strftime("%d %b %Y")
    except Exception:
        return "Date to be announced"


def pretty_time(iso):
    try:
        return datetime.fromisoformat(str(iso)).strftime("%H:%M")
    except Exception:
        return ""


def parse_date(iso):
    try:
        return datetime.strptime(str(iso)[:10], "%Y-%m-%d").date()
    except Exception:
        return None


def initials(name):
    parts = [p for p in str(name).replace("_", " ").replace(".", " ").split() if p]
    return ("".join(p[0] for p in parts[:2]) or "U").upper()


# ---------- html components ----------
def badge(text, kind="info"):
    return f'<span class="badge {kind}">{esc(text)}</span>'


def hero(title, subtitle="", chips=(), live=False):
    pill = '<div class="livepill">● LIVE</div>' if live else ""
    chip_html = "".join(f'<span class="chip">{esc(c)}</span>' for c in chips)
    return (f'<div class="hero">{pill}<div class="hero-title">{esc(title)}</div>'
            f'<div class="hero-sub">{esc(subtitle)}</div><div>{chip_html}</div></div>')


def kpis(items):
    cells = "".join(f'<div class="kpi"><div class="v">{esc(v)}</div><div class="l">{esc(l)}</div></div>'
                    for l, v in items)
    return f'<div class="kpis">{cells}</div>'


def notice(text, at=""):
    when = f" · {pretty_time(at)}" if at else ""
    return f'<div class="notice"><b>📢 Schedule update{esc(when)}</b><br>{esc(text)}</div>'


def timeline(events, now_min=None):
    rows = []
    for e in sorted(events, key=lambda x: x["start"]):
        planned = e.get("planned_start", e["start"])
        shift = e["start"] - planned
        end = e["start"] + e["duration"]
        cls, chips = "tl-item", []
        if shift > 0:
            cls += " shifted"
            chips.append(badge(f"Delayed by {shift} min", "bad"))
        elif shift < 0:
            chips.append(badge(f"Moved {abs(shift)} min earlier", "info"))
        else:
            chips.append(badge("On schedule", "ok"))
        if now_min is not None and e["start"] <= now_min < end:
            cls += " now"
            chips.append(badge("Happening now", "live"))
        was = f"<small>was {fmt(planned)}</small>" if shift else ""
        rows.append(
            f'<div class="{cls}"><div class="tl-time">{fmt(e["start"])}{was}</div>'
            f'<div class="tl-body"><div class="tl-name">{esc(e["name"])}</div>'
            f'<div class="tl-meta">{fmt(e["start"])} – {fmt(end)} · {e["duration"]} min</div>'
            f'<div>{"".join(chips)}</div></div></div>'
        )
    return f'<div class="tl">{"".join(rows)}</div>'


def vendor_card(v):
    rating = f'⭐ {v["rating"]}' if v.get("rating") else "No rating yet"
    dist = f'{v["distance_km"]} km away' if v.get("distance_km") is not None else "Distance unknown"
    score = (f'<span class="match">{int(v["score"] * 100)}% match</span>'
             if v.get("score") is not None else "")
    src = v.get("source", "")
    kind = "info" if src in ("Google Places", "OpenStreetMap") else "warn"
    return (f'<div class="vcard"><div class="vtop"><div class="vname">{esc(v["name"])}</div>{score}</div>'
            f'<div class="vmeta">{rating} · {dist}</div>'
            f'<div class="vmeta">📍 {esc(v.get("address") or "Address not listed")}</div>'
            f'<div class="vmeta">📞 {esc(v.get("phone") or "Phone not listed")}</div>'
            f'<div style="margin-top:8px">{badge(src or "Vendor", kind)}</div></div>')


def booking_card(b):
    kind = {"Requested": "warn", "Confirmed": "ok", "Cancelled": "bad"}.get(b["status"], "info")
    return (f'<div class="vname">{esc(b["vendor_name"])}</div>'
            f'<div class="vmeta">{esc(b["item_name"])} · {esc(b["event_time"])} · {esc(b["guests"])} guests</div>'
            f'<div class="vmeta">Requested on {esc(pretty_date(b["created"]))}</div>'
            f'<div>{badge(b["status"], kind)}{badge((b["category"] or "").title(), "info")}</div>')


def brand():
    return '<div class="brand"><div class="logo">🛟</div>Event Rescue</div>'


def user_chip(name, username):
    return (f'<div class="chipuser"><div class="avatar sm">{esc(initials(name))}</div>'
            f'<div><div style="font-weight:600;font-size:14px">{esc(name)}</div>'
            f'<div class="psub">@{esc(username)}</div></div></div>')


def profile_header(name, username, since, org):
    sub = f"@{username} · Member since {since}" + (f" · {org}" if org else "")
    return (f'<div class="prow"><div class="avatar">{esc(initials(name))}</div>'
            f'<div><div class="pname">{esc(name)}</div><div class="psub">{esc(sub)}</div></div></div>')


def login_hero():
    feats = [
        ("🔮", "Predict delays early", "A trained ML model scores every agenda item before problems happen."),
        ("💬", "Understand the mood", "Reads stress in messages and adapts the alert tone."),
        ("🤝", "Book nearby vendors", "Local caterers, decorators and photographers, ranked for you."),
        ("📲", "Live agenda by QR code", "Guests scan once and always see the latest timings."),
    ]
    cards = "".join(f'<div class="feat"><div class="ic">{i}</div><div><b>{esc(t)}</b><span>{esc(d)}</span></div></div>'
                    for i, t, d in feats)
    return ('<div style="height:5vh"></div><div class="brand"><div class="logo">🛟</div>Event Rescue</div>'
            '<div class="bigtitle">Run your event without the panic.</div>'
            '<div class="bigsub">An AI agent that watches your event, fixes the schedule and keeps everyone informed.</div>'
            + cards)