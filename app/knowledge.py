FAQS = {
    "block debit card": "If your card is lost or stolen, block it immediately using the official SecureBank mobile app or verified bank channel. Never share your PIN, CVV or OTP.",
    "lost card": "Block the card immediately using the official banking app or verified customer-care channel.",
    "branch timings": "Our demo branches are open Monday to Friday, 10 AM to 4 PM, and Saturday, 10 AM to 1 PM. Hours may vary by branch.",
    "kyc": "For KYC updates, use the official SecureBank app or visit a branch with valid documents.",
    "balance": "For account balance, use the official mobile app, internet banking, ATM or verified bank channel. This demo assistant cannot access live account balances.",
    "transaction": "Check transaction status in the official app or statement. If a transaction looks unauthorised, contact the bank immediately through its verified channel.",
    "card expiry": "You can request card renewal through the official banking app or by visiting your branch."
}

def find_answer(question):
    q = question.lower()
    for key, answer in FAQS.items():
        if key in q or all(word in q for word in key.split()):
            return answer
    return None
