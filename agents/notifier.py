import os
from dotenv import load_dotenv

load_dotenv()


def _template_alert(event_name, delay, level, stress, top_backup, new_time):
    backup_text = top_backup["name"] if top_backup else "no backup available"
    if stress >= 0.5:
        # organizer stressed -> short, action-oriented
        return (f"🚨 {event_name} is {delay} min late. "
                f"Backup: {backup_text}. Schedule updated. Approve?")
    return (f"⚠️ Risk alert ({level})\n"
            f"Event: {event_name}\nDelay: {delay} min\n"
            f"Suggested backup: {backup_text}\n"
            f"New start time: {new_time}\n"
            f"The schedule has been adjusted automatically.")


def build_alert(event_name, delay, level, prob, stress, emotion,
                top_backup, new_time):
    fallback = _template_alert(event_name, delay, level, stress, top_backup, new_time)

    if not os.getenv("GOOGLE_API_KEY"):
        return fallback, "TEMPLATE"

    try:
        from langchain_google_genai import ChatGoogleGenerativeAI
        llm = ChatGoogleGenerativeAI(model="gemini-2.5-flash", temperature=0.3)
        tone = (
            "The organizer is stressed. Write ONE short, calm, reassuring line "
            "with the key action only. Max 25 words."
            if stress >= 0.5 else
            "The organizer is calm. Write a clear, friendly alert of 3-4 short lines "
            "with the details."
        )
        prompt = (
            f"You are an event rescue assistant. {tone}\n\n"
            f"Event: {event_name}\nDelay: {delay} minutes\n"
            f"Risk level: {level} (probability {prob})\n"
            f"Organizer emotion: {emotion}\n"
            f"Suggested backup vendor: {top_backup['name'] if top_backup else 'none'}\n"
            f"New start time: {new_time}\n"
            "Write only the alert message, in English. Start with one emoji."
        )
        res = llm.invoke(prompt)
        text = res.content if isinstance(res.content, str) else str(res.content)
        return text.strip(), "LLM"
    except Exception as e:
        print("Notifier LLM failed, using template:", type(e).__name__)
        return fallback, "TEMPLATE"