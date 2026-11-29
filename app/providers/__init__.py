"""External providers. Groq (speech-to-text, extraction), Sarvam (patient voice), WhatsApp (later).

Every call has a timeout and raises ProviderUnavailable on any failure, so callers can fall back:
browser speech recognition, the rule parser, the browser's own voice, the in-app patient phone.
"""
