from agents.emotion import analyze_emotion

msgs = [
    "Everything is going well, thanks!",
    "Ayyo catering still not coming!! enna pannuven",
    "Photographer reached, starting in 10 minutes",
]
for m in msgs:
    print(m, "->", analyze_emotion(m))