from google import genai
from .config import settings
from .knowledge import find_answer

SYSTEM = (
    "You are SecureBank's concise customer-care assistant. "
    "Answer general educational questions accurately and simply. "
    "For bank-specific questions, use only the fictional demo bank FAQ context. "
    "Never claim access to live accounts or real customer data. "
    "Never ask for OTP, PIN, CVV, password, full card number or authentication secrets. "
    "For fraud or lost cards, direct customers to the official app or verified channel. "
    "If unsure about bank-specific information, offer a human callback."
)

def get_reply(message, language="en-IN", history=None):
    approved = find_answer(message)
    if approved and language != "hi-IN":
        return approved
    if settings.ai_mode == "live" and settings.gemini_api_key:
        client = genai.Client(api_key=settings.gemini_api_key)
        prompt = f"{SYSTEM}\nLanguage: {language}\nFAQ context: {approved or 'No matching FAQ'}\nHistory: {history or []}\nCustomer: {message}"
        result = client.models.generate_content(model=settings.gemini_model, contents=prompt)
        return result.text or "I could not process that. I can arrange a human callback."
    if language == "hi-IN":
        return "माफ़ कीजिए, मैं इस जानकारी की पुष्टि नहीं कर सकता। मैं आपके लिए बैंक कर्मचारी से कॉलबैक का अनुरोध कर सकता हूँ।"
    return approved or "I cannot verify that information from the demo records. I can arrange a human callback. Never share your OTP, PIN or CVV."
