import re

HIGH_INTENT = [
    "looking for a side hustle", "need a side hustle", "looking for extra income",
    "need extra income", "additional income", "second income", "income stream",
    "side business", "side hustle ideas", "how can i earn"
]
MEDIUM_INTENT = [
    "online business", "entrepreneurship", "business opportunity",
    "work remotely", "financial freedom", "passive income", "freelance"
]
NEGATIVE = [
    "hiring", "job opening", "crypto signals", "giveaway", "get rich quick",
    "loan", "urgent cash"
]

def score_prospect(text, bio=""):
    combined = f"{text or ''} {bio or ''}".lower()
    score = 0
    reasons = []
    for phrase in HIGH_INTENT:
        if phrase in combined:
            score += 22
            reasons.append(f"explicit interest: {phrase}")
    for phrase in MEDIUM_INTENT:
        if phrase in combined:
            score += 9
            reasons.append(f"related topic: {phrase}")
    if re.search(r"\b(anyone|recommend|advice|how do i|where can i)\b", combined):
        score += 8
        reasons.append("asking for advice or recommendations")
    if any(word in combined for word in NEGATIVE):
        score -= 15
        reasons.append("possible irrelevant/promotional wording")
    score = max(0, min(100, score))
    return score, "; ".join(dict.fromkeys(reasons)) or "weak keyword match"
