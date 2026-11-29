import joblib
import pandas as pd

_model = joblib.load("models/delay_model.joblib")

CATEGORY_MAP = {"catering": 0, "decor": 1, "photography": 2, "guests": 3}

def predict_delay_probability(category, vendor_rating, distance_km,
                              traffic, rain, past_delay_rate, reported_delay_min):
    row = pd.DataFrame([{
        "category": CATEGORY_MAP.get(category, 0),
        "vendor_rating": vendor_rating,
        "distance_km": distance_km,
        "traffic": traffic,
        "rain": rain,
        "past_delay_rate": past_delay_rate,
        "reported_delay_min": reported_delay_min,
    }])
    return round(float(_model.predict_proba(row)[0][1]), 2)

def risk_level(prob):
    if prob >= 0.7:
        return "HIGH"
    if prob >= 0.4:
        return "MEDIUM"
    return "LOW"