"""External providers behind small interfaces: transcribe(), extract(), speak(), send().
The first provider with a key set is used; on timeout or error we fall back down the chain."""
