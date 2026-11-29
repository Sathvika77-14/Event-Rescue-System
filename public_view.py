from datetime import date, datetime

import streamlit as st

import db
import ui


def _now_min(event_date):
    if event_date == date.today().isoformat():
        n = datetime.now()
        return n.hour * 60 + n.minute
    return None


@st.fragment(run_every=10)
def _live(token):
    ag = db.get_agenda_by_token(token)
    if not ag:
        st.markdown(ui.hero("Agenda not available",
                            "This link is no longer active. Please ask the organizer for a new QR code."),
                    unsafe_allow_html=True)
        return
    chips = [ui.pretty_date(ag["event_date"])]
    if ag["city"]:
        chips.append(ag["city"])
    st.markdown(ui.hero(ag["event_name"] or "Event agenda", "Live agenda. This page updates automatically.",
                        chips, live=True), unsafe_allow_html=True)
    if ag["notice"]:
        st.markdown(ui.notice(ag["notice"], ag["notice_at"]), unsafe_allow_html=True)
    if ag["events"]:
        st.markdown(ui.timeline(ag["events"], _now_min(ag["event_date"])), unsafe_allow_html=True)
    else:
        st.info("The organizer has not added any agenda items yet.")
    st.caption(f"Last changed by organizer: {ui.pretty_time(ag['updated'])} · "
               f"Checked at {datetime.now():%H:%M:%S}")


def render_public(token):
    ui.apply_theme(public=True)
    _live(token)