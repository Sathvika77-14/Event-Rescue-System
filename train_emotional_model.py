import os
import joblib
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.model_selection import train_test_split
from sklearn.metrics import accuracy_score

stressed = [
    "Ayyo catering still not coming!!", "This is a disaster, nothing is ready",
    "Please help, guests are arriving and decoration is incomplete",
    "Panic ayiduchu, photographer phone edukala", "Why is everything so late??",
    "Urgent! Vendor is not responding", "Enna panradhu, time illa, romba tension",
    "Worst vendor ever, still not here", "I am so angry, they are 1 hour late",
    "Seekiram vaanga, guests waiting!!", "Everything is going wrong, I can't handle this",
    "Still no update from caterer, getting worried", "Catering varala, enna pannuven",
    "Hurry up please, muhurtham time aagudhu", "We have a big problem, decor team cancelled",
    "Ayyo late aagudhu, call pannunga asap", "I am very stressed, nobody is picking up",
    "Delay again?! This is unacceptable", "Romba kovama irukku, vendor varala",
    "Help! Food is not ready and guests are hungry",
]
calm = [
    "Everything is on track", "Catering team reached the venue on time",
    "Decoration is done, looks great", "Photographer has arrived, all good",
    "Guests are arriving smoothly", "Ellam nalla pogudhu", "Vendor confirmed, will reach by 10 AM",
    "Thanks, all set for the event", "No issues so far, schedule is fine",
    "Sapadu ready, serve panna start pannalam", "Great work team, well done",
    "Stage setup completed before time", "Perfect, everything is under control",
    "Decor vendor says they will finish by 9", "Nalla irukku, romba thanks",
    "Music system tested and working", "Catering will arrive in 10 minutes as planned",
    "All vendors are in position", "Happy with the arrangements so far",
    "Guest list confirmed, no changes",
]

X = stressed + calm
y = [1] * len(stressed) + [0] * len(calm)

X_train, X_test, y_train, y_test = train_test_split(
    X, y, test_size=0.25, random_state=42, stratify=y
)

model = make_pipeline(
    TfidfVectorizer(ngram_range=(1, 2), lowercase=True),
    LogisticRegression(max_iter=1000),
)
model.fit(X_train, y_train)
print("Accuracy:", round(accuracy_score(y_test, model.predict(X_test)), 2))

model.fit(X, y)
os.makedirs("models", exist_ok=True)
joblib.dump(model, "models/emotion_model.joblib")
print("Emotion model saved!")