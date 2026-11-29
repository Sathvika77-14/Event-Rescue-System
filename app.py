import json
import os
from datetime import date

import pandas as pd
import streamlit as st

st.set_page_config(page_title="Event Rescue Agent", page_icon="🛟", layout="wide",
                   initial_sidebar_state="expanded")

from dotenv import load_dotenv

import booking
import db
import ui
from agenda_parser import (CATEGORIES, parse_agenda_text, parse_agenda_image,
                           build_events, hhmm_to_minutes)
from agents.backup import rank_backups
from agents.scheduler import fmt
from orchestrator import run_rescue
from public_view import render_public
from qr_utils import guess_local_ip, make_qr_png
from vendors_live import get_live_vendors

try:
    import plotly.express as px
    HAS_PLOTLY = True
except ImportError:
    HAS_PLOTLY = False

load_dotenv()
db.init_db()

# ---------- attendee page (opened by scanning the QR code, no login) ----------
_token = st.query_params.get("event")
if _token:
    render_public(_token)
    st.stop()

for _k, _v in {"user": None, "draft": None, "result": None}.items():
    st.session_state.setdefault(_k, _v)

ui.apply_theme()

VENDOR_CATS = ["catering", "decor", "photography"]
PAGES = ["🏠  Dashboard", "📝  Agenda", "🤝  Vendors", "📒  Bookings",
         "📲  Share (QR)", "👤  Profile", "🔔  History"]
EXAMPLE = (
    "08:00 Hall Decoration (2 hrs) - Rose Decor\n"
    "10:00 Photoshoot (1 hr) - Frame Studio\n"
    "11:00 Guest Arrival (1 hr)\n"
    "12:00 Lunch Service (90 min) - City Catering"
)


# ---------------- helpers ----------------
@st.cache_data(ttl=900, show_spinner=False)
def cached_vendors(place):
    return get_live_vendors(place)


def live_vendors(agenda):
    if agenda and agenda["city"]:
        return cached_vendors(agenda["city"])
    return {"vendors": [], "source": "none", "note": ""}


def persist(user, agenda, events):
    db.save_agenda(user["id"], agenda["event_name"] or "My Event", agenda["city"],
                   events, agenda["event_date"])


def load_sample(user, agenda):
    events = json.load(open("data/event.json"))["events"]
    name = agenda["event_name"] if agenda and agenda["event_name"] else "Sample Wedding"
    city = agenda["city"] if agenda else ""
    when = agenda["event_date"] if agenda and agenda["event_date"] else date.today().isoformat()
    db.save_agenda(user["id"], name, city, events, when)
    db.set_notice(user["id"], "")
    st.session_state.result = None
    st.session_state.flash = "Sample agenda loaded."


def schedule_df(evs):
    rows = []
    for e in evs:
        planned = e.get("planned_start", e.get("original_start", e["start"]))
        late = e["start"] - planned
        rows.append({
            "Event": e["name"], "Vendor": e["vendor"],
            "Start": fmt(e["start"]), "End": fmt(e["start"] + e["duration"]),
            "Delay vs plan (min)": late,
            "Status": "Delayed" if late > 0 else "On schedule",
            "start_min": e["start"], "end_min": e["start"] + e["duration"],
        })
    return pd.DataFrame(rows)


def show_gantt(df):
    base = pd.Timestamp("2026-01-01")
    g = df.copy()
    g["Begin"] = base + pd.to_timedelta(g["start_min"], unit="m")
    g["Finish"] = base + pd.to_timedelta(g["end_min"], unit="m")
    fig = px.timeline(g, x_start="Begin", x_end="Finish", y="Event", color="Status",
                      color_discrete_map={"On schedule": "#6ee7b7", "Delayed": "#fda4af"})
    fig.update_yaxes(autorange="reversed", title="")
    fig.update_xaxes(title="")
    fig.update_layout(height=300, margin=dict(l=0, r=0, t=10, b=0),
                      paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(255,255,255,0.5)")
    st.plotly_chart(fig, width="stretch")


def vendor_table(vendors):
    df = pd.DataFrame([{
        "Vendor": v["name"], "Rating": v.get("rating"), "Distance (km)": v.get("distance_km"),
        "Phone": v.get("phone") or None, "Address": v.get("address") or None,
        "Map": v.get("maps_url") or None, "Source": v.get("source", ""),
    } for v in vendors])
    st.dataframe(df, width="stretch", hide_index=True,
                 column_config={"Map": st.column_config.LinkColumn("Map", display_text="Open map")})


@st.dialog("Book this vendor")
def book_dialog(user, agenda, vendor, event):
    st.markdown(f"**{vendor['name']}** for **{event['name']}**")
    c1, c2 = st.columns(2)
    guests = c1.number_input("Number of guests", min_value=1, value=100, step=10)
    budget = c2.text_input("Budget (optional)", placeholder="For example: Rs. 50,000")
    notes = st.text_area("Notes for the vendor", placeholder="Menu, setup time, special requests")
    if st.button("Create booking request", type="primary"):
        profile = db.get_profile(user["id"])
        organizer = profile["full_name"] or user["username"]
        when = ui.pretty_date(agenda["event_date"]) if agenda["event_date"] else "To be confirmed"
        message = booking.booking_message(
            organizer, vendor["name"], event["name"], agenda["event_name"] or "my event",
            when, fmt(event["start"]), int(guests), budget.strip(), notes.strip())
        db.add_booking(user["id"], {
            "vendor_name": vendor["name"], "category": event["category"],
            "phone": vendor.get("phone", ""), "address": vendor.get("address", ""),
            "maps_url": vendor.get("maps_url", ""), "source": vendor.get("source", ""),
            "item_id": event["id"], "item_name": event["name"], "event_time": fmt(event["start"]),
            "guests": int(guests), "budget": budget.strip(), "notes": notes.strip(), "message": message,
        })
        st.session_state.flash = "Booking request created. Open the Bookings page to send it to the vendor."
        st.rerun()


def vendor_cards(vendors, event, user, agenda, prefix):
    if not vendors:
        st.info("No vendors found for this category yet.")
        return
    cols = st.columns(len(vendors))
    for i, (col, v) in enumerate(zip(cols, vendors)):
        with col:
            st.markdown(ui.vendor_card(v), unsafe_allow_html=True)
            b1, b2 = st.columns(2)
            if b1.button("Book", key=f"bk_{prefix}_{i}", type="primary"):
                book_dialog(user, agenda, v, event)
            if v.get("maps_url"):
                b2.link_button("Map", v["maps_url"])


# ---------------- login ----------------
def login_page():
    left, right = st.columns([1.2, 1], gap="large")
    with left:
        st.markdown(ui.login_hero(), unsafe_allow_html=True)
    with right:
        st.markdown("<div style='height:7vh'></div>", unsafe_allow_html=True)
        with ui.card("login"):
            st.markdown("### Welcome")
            st.caption("Log in or create an account to manage your event.")
            tab_in, tab_up = st.tabs(["Log in", "Create account"])
            with tab_in:
                with st.form("login_form"):
                    u = st.text_input("Username")
                    p = st.text_input("Password", type="password")
                    go = st.form_submit_button("Log in", type="primary")
                if go:
                    user = db.verify_user(u, p)
                    if user:
                        st.session_state.user = user
                        st.rerun()
                    else:
                        st.error("Incorrect username or password.")
            with tab_up:
                with st.form("signup_form"):
                    u2 = st.text_input("Choose a username")
                    p2 = st.text_input("Choose a password", type="password")
                    p3 = st.text_input("Confirm password", type="password")
                    go2 = st.form_submit_button("Create account", type="primary")
                if go2:
                    if p2 != p3:
                        st.error("Passwords do not match.")
                    else:
                        ok, msg = db.create_user(u2, p2)
                        (st.success if ok else st.error)(msg)


# ---------------- dashboard ----------------
def dashboard_page(user, agenda):
    if not agenda or not agenda["events"]:
        st.markdown(ui.hero("Welcome to Event Rescue",
                            "Add your agenda to start monitoring your event.",
                            ["1. Add agenda", "2. Share the QR code", "3. Stay ahead of delays"]),
                    unsafe_allow_html=True)
        with ui.card("empty"):
            st.write("You have no agenda yet. Open the Agenda page to type it or upload a picture, "
                     "or start with a sample.")
            if st.button("Load the sample agenda", type="primary"):
                load_sample(user, agenda)
                st.rerun()
        return

    events = agenda["events"]
    labels = {f"{e['name']} ({fmt(e['start'])})": e["id"] for e in events}
    delayed = sum(1 for e in events if e["start"] != e.get("planned_start", e["start"]))
    stats = db.stats(user["id"])
    unassigned = [e for e in events if e["category"] in VENDOR_CATS and e["vendor"] in ("Not assigned", "")]

    chips = [ui.pretty_date(agenda["event_date"])]
    if agenda["city"]:
        chips.append(agenda["city"])
    st.markdown(ui.hero(agenda["event_name"] or "My Event", "Your live event control room", chips),
                unsafe_allow_html=True)
    st.markdown(ui.kpis([("Agenda items", len(events)), ("Delayed items", delayed),
                         ("Bookings confirmed", f"{stats['confirmed']}/{stats['bookings']}"),
                         ("Attendee QR link", "Active")]), unsafe_allow_html=True)
    if unassigned:
        st.info(f"{len(unassigned)} agenda item(s) have no vendor yet. Open the Vendors page to see "
                "automatic suggestions and book them.")

    with ui.card("report"):
        st.markdown("**Report a delay**")
        c1, c2, c3 = st.columns(3)
        pick = c1.selectbox("Affected item", list(labels))
        delay = c2.slider("Delay (minutes)", 0, 90, 40)
        traffic_label = c3.selectbox("Traffic", ["Low", "Medium", "High"], index=1)
        message = st.text_area("Latest message from the organizer or vendor",
                               value="The vendor has not arrived yet and guests are waiting!", height=80)
        c4, c5 = st.columns([1, 3])
        rain = c4.checkbox("Rain expected")
        run = c5.button("🚨 Run rescue agent", type="primary")

    if run:
        with st.spinner("Agents are working..."):
            live = live_vendors(agenda)
            res = run_rescue(labels[pick], delay, message or "No message",
                             {"Low": 0, "Medium": 1, "High": 2}[traffic_label], int(rain),
                             events=events, vendors=live["vendors"])
        res["vendor_source"] = live["source"]
        st.session_state.result = res
        db.add_alert(user["id"], res["level"], f"{pick} | {delay} min | {res['alert']}")

    res = st.session_state.result
    left, right = st.columns([3, 2], gap="large")
    with left:
        with ui.card("timeline"):
            st.markdown("**📅 Live timeline**")
            evs = res["new_schedule"] if res and res.get("new_schedule") else events
            df = schedule_df(evs)
            if HAS_PLOTLY:
                show_gantt(df)
            st.dataframe(df[["Event", "Vendor", "Start", "End", "Delay vs plan (min)", "Status"]],
                         width="stretch", hide_index=True)
    with right:
        with ui.card("analysis"):
            st.markdown("**🧠 Agent analysis**")
            if res is None:
                st.info("Choose an item above and click Run rescue agent.")
            else:
                m1, m2 = st.columns(2)
                m1.metric("Final risk", f"{res['final_risk']:.0%}", res["level"], delta_color="off")
                m2.metric("Stress", f"{res['stress']:.0%}", res["emotion"], delta_color="off")
                st.caption(f"ML delay probability {res['delay_prob']:.0%} · Emotion by {res['emotion_source']} "
                           f"· Alert by {res['alert_source']}")
                st.code(" → ".join(res["trace"]), language=None)
                (st.error if res["level"] == "HIGH" else st.warning if res["level"] == "MEDIUM"
                 else st.success)(res["alert"])

    if res and res.get("new_schedule") and res["level"] != "LOW":
        with ui.card("publish"):
            st.markdown("**Publish this change to attendees?**")
            st.caption("Applying updates your agenda and the page attendees see when they scan the QR code.")
            if st.button("✅ Apply and publish to attendees", type="primary"):
                old = {e["id"]: e for e in events}
                clean = []
                for e in res["new_schedule"]:
                    item = {k: v for k, v in e.items() if k not in ("original_start", "shifted_by")}
                    item["planned_start"] = old[e["id"]].get("planned_start", old[e["id"]]["start"])
                    clean.append(item)
                persist(user, agenda, clean)
                db.set_notice(user["id"], f"{res['event']['name']} is running {res['delay_min']} min late. "
                                          "Times below have been updated.")
                st.session_state.result = None
                st.session_state.flash = "Published. Attendees will see the new timings within seconds."
                st.rerun()

    if res and res.get("backups"):
        st.markdown("### 🔁 Backup vendors for this problem")
        if res.get("vendor_source") in ("none", None):
            st.info("Showing sample vendors. Add an event location on the Agenda page for real local vendors.")
        else:
            st.caption(f"Live vendor data from {res['vendor_source']}.")
        vendor_cards(res["backups"], res["event"], user, agenda, "rescue")


# ---------------- agenda ----------------
def agenda_page(user, agenda):
    st.markdown(ui.hero("Your event agenda", "Type it, paste it or upload a picture. You can correct it before saving."),
                unsafe_allow_html=True)
    with ui.card("meta"):
        c1, c2, c3 = st.columns([2, 2, 1])
        ev_name = c1.text_input("Event name", value=agenda["event_name"] if agenda else "",
                                placeholder="For example: Annual College Fest")
        city = c2.text_input("Event location (area or venue address)",
                             value=agenda["city"] if agenda else "",
                             placeholder="Used to find vendors near you")
        existing = ui.parse_date(agenda["event_date"]) if agenda else None
        ev_date = c3.date_input("Event date", value=existing or date.today())
        if agenda and st.button("Save event details"):
            db.save_agenda(user["id"], ev_name.strip() or "My Event", city.strip(),
                           agenda["events"], ev_date.isoformat())
            st.session_state.flash = "Event details saved."
            st.rerun()

    with ui.card("input"):
        mode = st.radio("How would you like to add your agenda?",
                        ["Type or paste text", "Upload a picture"], horizontal=True)
        if mode == "Type or paste text":
            text = st.text_area("Agenda text", height=170, placeholder=EXAMPLE)
            st.caption("One item per line: start time first, duration in brackets, vendor after a dash.")
            if st.button("Read agenda", type="primary", key="read_text"):
                if not text.strip():
                    st.warning("Please type or paste your agenda first.")
                else:
                    with st.spinner("Reading your agenda..."):
                        try:
                            st.session_state.draft = parse_agenda_text(text)
                        except Exception as e:
                            st.error(f"Could not read the agenda: {e}")
        else:
            up = st.file_uploader("Upload a picture of your agenda", type=["png", "jpg", "jpeg", "webp"])
            if up:
                st.image(up, caption="Uploaded agenda", width=380)
                if st.button("Read agenda from picture", type="primary", key="read_img"):
                    with st.spinner("Reading the picture..."):
                        try:
                            st.session_state.draft = parse_agenda_image(up.getvalue(), up.type or "image/png")
                        except Exception as e:
                            st.error(f"Could not read the picture: {e}")
        if st.button("Or load the sample wedding agenda"):
            load_sample(user, agenda)
            st.rerun()

    draft = st.session_state.draft
    if draft:
        with ui.card("draft"):
            st.markdown("**Review and correct the agenda, then save it.**")
            st.caption(f"Read using: {draft['source']}. Saving replaces your current agenda.")
            df = pd.DataFrame([{
                "Item": i["name"], "Start (HH:MM)": fmt(i["start"]), "Duration (min)": i["duration"],
                "Category": i["category"], "Vendor": i["vendor"],
            } for i in draft["items"]])
            edited = st.data_editor(
                df, num_rows="dynamic", width="stretch", key="draft_editor",
                column_config={
                    "Category": st.column_config.SelectboxColumn(options=CATEGORIES, required=True),
                    "Duration (min)": st.column_config.NumberColumn(min_value=5, max_value=720, step=5),
                })
            if st.button("Save agenda", type="primary", key="save_agenda"):
                try:
                    raw = []
                    for _, r in edited.iterrows():
                        name = str(r["Item"]).strip()
                        if not name or name in ("None", "nan"):
                            continue
                        dur = 60 if pd.isna(r["Duration (min)"]) else int(r["Duration (min)"])
                        cat = r["Category"] if r["Category"] in CATEGORIES else "other"
                        vendor = "" if pd.isna(r["Vendor"]) else str(r["Vendor"]).strip()
                        raw.append({"name": name, "start": hhmm_to_minutes(r["Start (HH:MM)"]),
                                    "duration": dur, "category": cat, "vendor": vendor})
                    if not raw:
                        raise ValueError("Add at least one agenda item.")
                    title = ev_name.strip() or draft.get("event_name") or "My Event"
                    db.save_agenda(user["id"], title, city.strip(), build_events(raw), ev_date.isoformat())
                    db.set_notice(user["id"], "")
                    st.session_state.draft = None
                    st.session_state.result = None
                    st.session_state.flash = "Agenda saved. Your QR code now shows this agenda."
                    st.rerun()
                except Exception as e:
                    st.error(str(e))

    if agenda and agenda["events"]:
        with ui.card("saved"):
            st.markdown("**Current saved agenda**")
            st.dataframe(schedule_df(agenda["events"])[["Event", "Vendor", "Start", "End"]],
                         width="stretch", hide_index=True)


# ---------------- vendors ----------------
def vendors_page(user, agenda):
    st.markdown(ui.hero("Vendors near your event",
                        "Automatic suggestions for every agenda item, ranked by rating, distance and price."),
                unsafe_allow_html=True)
    if not agenda or not agenda["events"]:
        st.info("Add your agenda first.")
        return
    if not agenda["city"]:
        st.warning("Add your event location on the Agenda page to see live local vendors. "
                   "Sample vendors are shown for now.")
    with st.spinner("Finding vendors near your event..."):
        live = live_vendors(agenda)
    if live["source"] != "none":
        st.caption(f"Live data from {live['source']}. Distances are measured from your event location.")
    if live["note"]:
        st.warning(live["note"])

    for e in agenda["events"]:
        if e["category"] not in VENDOR_CATS:
            continue
        picks = rank_backups(e["category"], e["vendor"], vendors=live["vendors"], top_n=3)
        st.markdown(f"#### {e['name']} · {fmt(e['start'])}")
        if e["vendor"] in ("Not assigned", ""):
            st.caption("No vendor assigned yet. Top suggestions:")
        else:
            st.caption(f"Current vendor: {e['vendor']}. Alternatives:")
        vendor_cards(picks, e, user, agenda, f"v_{e['id']}")

    with st.expander("Browse all nearby vendors"):
        cat = st.selectbox("Category", VENDOR_CATS, format_func=lambda x: x.title())
        if st.button("Refresh live results"):
            cached_vendors.clear()
            st.rerun()
        rows = [v for v in live["vendors"] if v["category"] == cat]
        if rows:
            vendor_table(rows)
        else:
            st.info("No live vendors found in this category.")


# ---------------- bookings ----------------
def bookings_page(user, agenda):
    st.markdown(ui.hero("Your bookings", "Track every vendor request in one place."), unsafe_allow_html=True)
    st.caption("Requests are sent to vendors through WhatsApp or a phone call. "
               "Mark a request as confirmed after the vendor replies.")
    rows = db.list_bookings(user["id"])
    if not rows:
        st.info("No bookings yet. Open the Vendors page and click Book on a vendor.")
        return
    for b in rows:
        with ui.card(f"bk{b['id']}"):
            st.markdown(ui.booking_card(b), unsafe_allow_html=True)
            c1, c2, c3, c4 = st.columns(4)
            link = booking.wa_link(b["phone"], b["message"])
            if link:
                c1.link_button("Send on WhatsApp", link)
            else:
                c1.caption("No phone number listed.")
            if b["maps_url"]:
                c2.link_button("Open map", b["maps_url"])
            if b["status"] == "Requested":
                if c3.button("Mark confirmed", key=f"cf{b['id']}", type="primary"):
                    if agenda and agenda["events"]:
                        evs = agenda["events"]
                        for e in evs:
                            if e["id"] == b["item_id"]:
                                e["vendor"] = b["vendor_name"]
                        persist(user, agenda, evs)
                    db.set_booking_status(user["id"], b["id"], "Confirmed")
                    st.session_state.flash = f"{b['vendor_name']} confirmed and assigned to {b['item_name']}."
                    st.rerun()
                if c4.button("Cancel request", key=f"cx{b['id']}"):
                    db.set_booking_status(user["id"], b["id"], "Cancelled")
                    st.rerun()
            with st.expander("View request message"):
                st.code(b["message"], language=None)


# ---------------- share (QR) ----------------
def share_page(user, agenda):
    st.markdown(ui.hero("Share your live agenda",
                        "Attendees scan one QR code and always see the latest timings."),
                unsafe_allow_html=True)
    if not agenda or not agenda["events"]:
        st.info("Add your agenda first.")
        return
    default_base = os.getenv("PUBLIC_BASE_URL") or f"http://{guess_local_ip()}:{st.get_option('server.port')}"
    left, right = st.columns([1, 1.2], gap="large")
    with left:
        with ui.card("qr"):
            base = st.text_input("App address used in the QR code", value=default_base)
            url = f"{base.rstrip('/')}/?event={agenda['share_token']}"
            png = make_qr_png(url)
            st.image(png, width=280)
            st.download_button("Download QR code (PNG)", png, file_name="agenda_qr.png", mime="image/png")
            st.code(url, language=None)
            st.link_button("Open attendee view", url)
    with right:
        with ui.card("how"):
            st.markdown("**How it works**")
            st.markdown(
                "- Print or display this QR code at the venue.\n"
                "- Attendees scan it and see the agenda. No login needed.\n"
                "- When you click **Apply and publish** on the Dashboard, the attendee page updates "
                "within about 10 seconds. The QR code never changes.\n"
                "- Phones must be able to reach the app address above, for example by being on the same WiFi.")
            if st.button("Generate a new link (the old QR stops working)"):
                db.regenerate_token(user["id"])
                st.session_state.flash = "New link generated. Download the new QR code."
                st.rerun()
        with ui.card("preview"):
            st.markdown("**What attendees see**")
            if agenda["notice"]:
                st.markdown(ui.notice(agenda["notice"], agenda["notice_at"]), unsafe_allow_html=True)
            st.markdown(ui.timeline(agenda["events"]), unsafe_allow_html=True)


# ---------------- profile ----------------
def profile_page(user):
    info = db.get_user(user["id"])
    prof = db.get_profile(user["id"])
    stats = db.stats(user["id"])
    display = prof["full_name"] or user["username"]
    with ui.card("pr_head"):
        st.markdown(ui.profile_header(display, user["username"], ui.pretty_date(info["created"]),
                                      prof["organization"]), unsafe_allow_html=True)
        st.markdown(ui.kpis([("Booking requests", stats["bookings"]), ("Confirmed", stats["confirmed"]),
                             ("Alerts received", stats["alerts"])]), unsafe_allow_html=True)
        if st.toggle("Show my contact details"):
            st.write(f"**Email:** {prof['email'] or 'Not added'}")
            st.write(f"**Phone:** {prof['phone'] or 'Not added'}")
            st.write(f"**Organization:** {prof['organization'] or 'Not added'}")
            st.write(f"**Location:** {prof['location'] or 'Not added'}")
            st.write(f"**About:** {prof['bio'] or 'Not added'}")
    with ui.card("pr_edit"):
        st.markdown("**Edit profile**")
        with st.form("profile_form"):
            c1, c2 = st.columns(2)
            full_name = c1.text_input("Full name", value=prof["full_name"])
            email = c2.text_input("Email", value=prof["email"])
            phone = c1.text_input("Phone", value=prof["phone"])
            org = c2.text_input("Organization", value=prof["organization"])
            loc = st.text_input("Location", value=prof["location"])
            bio = st.text_area("About", value=prof["bio"], height=90)
            if st.form_submit_button("Save profile", type="primary"):
                db.save_profile(user["id"], {"full_name": full_name, "email": email, "phone": phone,
                                             "organization": org, "location": loc, "bio": bio})
                st.session_state.flash = "Profile saved."
                st.rerun()
    with ui.card("pr_pw"):
        st.markdown("**Change password**")
        with st.form("pw_form"):
            old = st.text_input("Current password", type="password")
            new = st.text_input("New password", type="password")
            if st.form_submit_button("Update password"):
                ok, msg = db.change_password(user["id"], old, new)
                (st.success if ok else st.error)(msg)


# ---------------- history ----------------
def history_page(user):
    st.markdown(ui.hero("Alert history", "Every rescue alert generated for your event."), unsafe_allow_html=True)
    rows = db.get_alerts(user["id"])
    if not rows:
        st.info("No alerts yet. Run the rescue agent from the Dashboard.")
    for created, level, text in rows:
        (st.error if level == "HIGH" else st.warning if level == "MEDIUM" else st.success)(
            f"**{created}** | {level}\n\n{text}")


# ---------------- main ----------------
user = st.session_state.user
if user is None:
    login_page()
    st.stop()

agenda = db.load_agenda(user["id"])
profile = db.get_profile(user["id"])
display_name = profile["full_name"] or user["username"]

with st.sidebar:
    st.markdown(ui.brand(), unsafe_allow_html=True)
    page = st.radio("Navigate", PAGES, label_visibility="collapsed")
    st.markdown(ui.user_chip(display_name, user["username"]), unsafe_allow_html=True)
    if st.button("Log out"):
        st.session_state.clear()
        st.rerun()

if st.session_state.get("flash"):
    st.success(st.session_state.pop("flash"))

if page == PAGES[0]:
    dashboard_page(user, agenda)
elif page == PAGES[1]:
    agenda_page(user, agenda)
elif page == PAGES[2]:
    vendors_page(user, agenda)
elif page == PAGES[3]:
    bookings_page(user, agenda)
elif page == PAGES[4]:
    share_page(user, agenda)
elif page == PAGES[5]:
    profile_page(user)
else:
    history_page(user)