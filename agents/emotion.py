import os
import joblib
from dotenv import load_dotenv
from pydantic import BaseModel, Field

load_dotenv()


class EmotionResult(BaseModel):
    emotion: str = Field(description="one of: calm, worried, stressed, angry, panic")
    stress: float = Field(description="stress level from 0.0 (calm) to 1.0 (extreme panic)")


PROMPT = (
    "You analyse messages from an event organizer or vendor. The message may be "
    "English, Tamil, or Tanglish (Tamil written in English letters). "
    "Return the emotion and a stress score between 0 and 1.\n\nMessage: {message}"
)


def _llm_emotion(message):
    from langchain_google_genai import ChatGoogleGenerativeAI
    llm = ChatGoogleGenerativeAI(model="gemini-2.5-flash", temperature=0)
    structured = llm.with_structured_output(EmotionResult)
    res = structured.invoke(PROMPT.format(message=message))
    return {"emotion": res.emotion, "stress": round(float(res.stress), 2), "source": "LLM"}


_ml_model = None


def _ml_emotion(message):
    global _ml_model
    if _ml_model is None:
        _ml_model = joblib.load("models/emotion_model.joblib")
    p = float(_ml_model.predict_proba([message])[0][1])
    label = "stressed" if p >= 0.5 else "calm"
    return {"emotion": label, "stress": round(p, 2), "source": "ML"}


def analyze_emotion(message):
    if os.getenv("GOOGLE_API_KEY"):
        try:
            return _llm_emotion(message)
        except Exception as e:
            print("LLM failed, using ML fallback:", type(e).__name__)
    return _ml_emotion(message)