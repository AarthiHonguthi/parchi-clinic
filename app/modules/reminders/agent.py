"""Saathi's call as a small conversation. Pure Python, no I/O, no LLM.

The patient answers in their own words, for one medicine or all of them at once ("dono le li",
"Crocin li, Aspirin baad mein"). As soon as every medicine has a clear answer the call closes:
Saathi does not read the answers back or ask "is that right?" (12 Dec phone test: a clear
"haan le li" followed by a second question felt like she had not listened).

  - What was understood is merged into the answers (a later answer for the same medicine
    replaces an earlier one).
  - Medicines still without an answer are asked about by name.
  - Nothing understood -> ask once more; still nothing -> those medicines are unclear (never
    guessed, rule 3).
  - A question from the patient ("kaunsi dawai?") is answered by saying the medicines again; it
    is not counted as a failed answer.

Closing: "very good" when everything was taken; for a missed or later medicine a gentle "no
problem, please take it" with that medicine; then goodbye.

Understanding the words is done elsewhere (intents.understand). This module only decides what
happens next. A turn is a list of (line key, argument): the argument is None, a medicine index,
or a list of medicine indexes. The service turns those into fixed sentences (rule 10).
"""

OUTCOME = {"yes": "taken", "no": "not_taken", "later": "not_yet"}
MAX_TRIES = 2  # nothing understood this many times in a row -> unclear
MAX_QUESTIONS = 3  # the patient's own questions answered per call (then treated as unclear)

Turn = list[tuple[str, int | list[int] | None]]


def opening(n_items: int) -> tuple[dict, Turn]:
    """The first thing Saathi says when the patient picks up."""
    state = {"answers": {}, "tries": 0}
    if not n_items:
        return state, [("bye", None)]
    return state, [("greet", None), ("ask_all", None)]


def _pending(answers: dict, n: int) -> list[int]:
    return [i for i in range(n) if str(i) not in answers]


def _closing(answers: dict, n: int) -> Turn:
    """Everything taken: 'very good'. Otherwise a word for what was taken, a gentle reminder for
    each missed or later medicine, and for unclear ones a plain 'please take them on time'."""
    taken = [i for i in range(n) if answers.get(str(i)) == "taken"]
    missed = [i for i in range(n) if answers.get(str(i)) == "not_taken"]
    later = [i for i in range(n) if answers.get(str(i)) == "not_yet"]
    unclear = len(taken) + len(missed) + len(later) < n
    if taken and not (missed or later or unclear):
        say: Turn = [("yes", None)]
    else:
        say = [("said_taken", i) for i in taken]
        say += [("no", i) for i in missed] + [("later", i) for i in later]
        if unclear:
            say.append(("skip", None))
    return say + [("bye", None)]


def _done(state: dict, answers: dict, n: int) -> dict:
    record = {i: answers.get(str(i), "unclear") for i in range(n)}
    new = state | {"answers": answers}
    return {"state": new, "record": record, "say": _closing(answers, n), "done": True}


def step(state: dict, n_items: int, heard: dict) -> dict:
    """Apply what the patient said: heard = {"items": {index: 'yes'|'no'|'later'},
    "question": bool}. Returns the new state, the outcomes to record ({index: outcome}, only when
    the call is finished, else None), the lines to say, and whether the call is done."""
    n = n_items
    answers = dict(state.get("answers") or {})
    tries = state.get("tries", 0)
    items = {int(i): a for i, a in (heard.get("items") or {}).items() if 0 <= int(i) < n}
    items = {i: a for i, a in items.items() if a in OUTCOME}

    if n == 0:
        return _done(state, answers, n)

    asked = state.get("questions", 0)
    if heard.get("question") and not items and asked < MAX_QUESTIONS:
        pending = _pending(answers, n)
        ask = ("ask_all", None) if len(pending) == n else ("ask_some", pending)
        new = state | {"questions": asked + 1}
        return {"state": new, "record": None, "say": [("explain", None), ask], "done": False}

    if items:
        answers |= {str(i): OUTCOME[a] for i, a in items.items()}
        tries = 0
    else:
        tries += 1
        if tries >= MAX_TRIES:
            return _done(state, answers, n)  # what is still pending is recorded as unclear
        pending = _pending(answers, n)
        ask = ("ask_all", None) if len(pending) == n else ("ask_some", pending)
        new = state | {"answers": answers, "tries": tries}
        return {"state": new, "record": None, "say": [("again", None), ask], "done": False}

    pending = _pending(answers, n)
    if pending:
        new = state | {"answers": answers, "tries": tries}
        return {"state": new, "record": None, "say": [("ask_some", pending)], "done": False}
    return _done(state, answers, n)
