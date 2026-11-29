"""
n-process worker: polls the outbox and reminder rows, sends with retry and backoff, dedupes by key.
"""
