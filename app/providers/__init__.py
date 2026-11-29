"""External providers. Groq (speech-to-text, extraction, free tier) and WhatsApp (optional).

Every call has a timeout and raises ProviderUnavailable on any failure, so callers can fall back:
browser speech recognition, the rule parser, the in-app patient phone.
"""
