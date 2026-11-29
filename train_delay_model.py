import os
import numpy as np
import pandas as pd
import joblib
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import train_test_split
from sklearn.metrics import accuracy_score, classification_report

np.random.seed(42)
N = 3000  # 3000 sample vendor situations

# 1. Synthetic data create pannrom
df = pd.DataFrame({
    "category": np.random.randint(0, 4, N),            # 0 catering, 1 decor, 2 photography, 3 guests
    "vendor_rating": np.round(np.random.uniform(3.0, 5.0, N), 1),
    "distance_km": np.random.randint(1, 25, N),
    "traffic": np.random.randint(0, 3, N),             # 0 low, 1 medium, 2 high
    "rain": np.random.randint(0, 2, N),                # 0 no, 1 yes
    "past_delay_rate": np.round(np.random.uniform(0, 0.5, N), 2),
    "reported_delay_min": np.random.choice([0, 0, 0, 10, 20, 30, 45], N),
})

# 2. Delay aagumaa nu decide pannura rule (+ konjam randomness)
score = (
    0.04 * df["distance_km"]
    + 0.8 * df["traffic"]
    + 0.9 * df["rain"]
    + 4.0 * df["past_delay_rate"]
    + 0.05 * df["reported_delay_min"]
    - 0.6 * (df["vendor_rating"] - 3)
)
score = score + np.random.normal(0, 0.5, N)
df["delayed"] = (score > 3.0).astype(int)

print("Delayed %:", round(df["delayed"].mean() * 100, 1))

# 3. Train / test split
X = df.drop("delayed", axis=1)
y = df["delayed"]
X_train, X_test, y_train, y_test = train_test_split(
    X, y, test_size=0.2, random_state=42, stratify=y
)

# 4. Random Forest train
model = RandomForestClassifier(n_estimators=100, random_state=42)
model.fit(X_train, y_train)

# 5. Accuracy check
pred = model.predict(X_test)
print("Accuracy:", round(accuracy_score(y_test, pred), 3))
print(classification_report(y_test, pred))

# 6. Which feature mukkiyam
imp = pd.Series(model.feature_importances_, index=X.columns).sort_values(ascending=False)
print("Feature importance:")
print(imp.round(3))

# 7. Model save
os.makedirs("models", exist_ok=True)
joblib.dump(model, "models/delay_model.joblib")
df.to_csv("data/synthetic_delay_data.csv", index=False)
print("Model saved!")