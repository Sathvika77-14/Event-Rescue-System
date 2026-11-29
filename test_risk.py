from agents.risk import predict_delay_probability, risk_level

p1 = predict_delay_probability("catering", 4.8, 3, 0, 0, 0.05, 0)
print("Safe case:", p1, risk_level(p1))

p2 = predict_delay_probability("catering", 3.5, 20, 2, 1, 0.4, 45)
print("Risky case:", p2, risk_level(p2))