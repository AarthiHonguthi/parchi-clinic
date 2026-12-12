"""Saathi's call as a small conversation. Pure Python, no I/O, no LLM.

The patient answers in their own words, for one medicine or all of them at once ("dono le li",
"Crocin li, Aspirin baad mein"). Saathi then reads back what she understood and asks if it is
right. The patient can correct her ("nahi, Aspirin nahi li") as many times as needed, up to
MAX_ROUNDS. Nothing is written to the history until the patient says it is right.

  ask      -> the patient says something. What was understood is merged into the answers
              (a later answer for the same medicine replaces an earlier one: that is the
              "delete" the keypad never had). Medicines still without an answer are asked about
              by name. Nothing understood -> ask once more; still nothing -> those medicines are
              unclear (never guessed, rule 3).
  confirm  -> "Crocin le li. Aspirin baad mein. Sahi hai?"
              yes        -> saved, closing lines, goodbye.
              correction -> merged, read back again.
              plain no   -> start over ("Theek hai, phir se bataiye").

Understanding the words is done elsewhere (intents.understand). This module only decides what
happens next. A turn is a list of (line key, argument): the argument is None, a medicine index,
or a list of medicine indexes. The service turns those into fixed sentences (rule 10).
"""

OUTCOME = {"yes": "taken", "no": "not_taken", "later": "not_yet"}
MAX_TRIES = 2  # nothing understood this many times in a row -> unclear
MAX_ROUNDS = 3  # read back this many times without a yes -> unclear

Turn = list[tuple[str, int | list[int] | None]]


def opening(n_items: int) -> tuple[dict, Turn]:
    """The first thing Saathi says when the patient picks up."""
    state = {"phase": "ask", "answers": {}, "tries": 0, "rounds": 0}
    if not n_items:
        return state, [("bye", None)]
    return state, [("greet", None), ("ask_all", None)]


def _pending(answers: dict, n: int) -> list[int]:
    return [i for i in range(n) if str(i) not in answers]


def _read_back(answers: dict, n: int) -> Turn:
    key = {"taken": "said_taken", "not_yet": "said_later", "not_taken": "said_no"}
    say: Turn = [(key[answers[str(i)]], i) for i in range(n) if answers[str(i)] in key]
    return say + [("right", None)]


def _closing(answers: dict, n: int) -> Turn:
    """'Bahut achha' if everything was taken, else a reminder to take the rest, then goodbye."""
    later = [i for i in range(n) if answers.get(str(i)) == "not_yet"]
    missed = [i for i in range(n) if answers.get(str(i)) == "not_taken"]
    say: Turn = [("no", i) for i in missed] + [("later", i) for i in later]
    if not say and any(v == "taken" for v in answers.values()):
        say = [("yes", None)]
    return say + [("bye", None)]


def _done(state: dict, answers: dict, n: int, say: Turn) -> dict:
    record = {i: answers.get(str(i), "unclear") for i in range(n)}
    return {"state": state | {"answers": answers}, "record": record, "say": say, "done": True}


def step(state: dict, n_items: int, heard: dict) -> dict:
    """Apply what the patient said: heard = {"items": {index: 'yes'|'no'|'later'},
    "confirm": 'yes'|'no'|None}. Returns the new state, the outcomes to record ({index: outcome},
    only when the call is finished, else None), the lines to say, and whether the call is done."""
    n = n_items
    answers = dict(state.get("answers") or {})
    phase = state.get("phase", "ask")
    tries, rounds = state.get("tries", 0), state.get("rounds", 0)
    items = {int(i): a for i, a in (heard.get("items") or {}).items() if 0 <= int(i) < n}
    items = {i: a for i, a in items.items() if a in OUTCOME}
    confirm = heard.get("confirm")

    if n == 0:
        return _done(state, answers, n, [("bye", None)])

    if phase == "confirm":
        if items:  # a correction: "nahi, Aspirin baad mein"
            answers |= {str(i): OUTCOME[a] for i, a in items.items()}
            rounds += 1
        elif confirm == "yes":
            return _done(state, answers, n, _closing(answers, n))
        elif confirm == "no":
            rounds += 1
            if rounds >= MAX_ROUNDS:
                return _done(state, {}, n, [("skip", None), ("bye", None)])
            new = {"phase": "ask", "answers": {}, "tries": 0, "rounds": rounds}
            return {"state": new, "record": None, "say": [("redo", None)], "done": False}
        else:
            tries += 1
            if tries >= MAX_TRIES:
                return _done(state, {}, n, [("skip", None), ("bye", None)])
            new = state | {"tries": tries}
            return {"state": new, "record": None, "say": [("right_again", None)], "done": False}
        if rounds >= MAX_ROUNDS:
            return _done(state, {}, n, [("skip", None), ("bye", None)])
        new = {"phase": "confirm", "answers": answers, "tries": 0, "rounds": rounds}
        return {"state": new, "record": None, "say": _read_back(answers, n), "done": False}

    # phase == "ask"
    if items:
        answers |= {str(i): OUTCOME[a] for i, a in items.items()}
        tries = 0
    else:
        tries += 1
        if tries >= MAX_TRIES:
            for i in _pending(answers, n):
                answers[str(i)] = "unclear"
        else:
            pending = _pending(answers, n)
            ask = ("ask_all", None) if len(pending) == n else ("ask_some", pending)
            new = state | {"answers": answers, "tries": tries}
            return {"state": new, "record": None, "say": [("again", None), ask], "done": False}
    pending = _pending(answers, n)
    if pending:
        new = {"phase": "ask", "answers": answers, "tries": tries, "rounds": rounds}
        return {"state": new, "record": None, "say": [("ask_some", pending)], "done": False}
    if all(v == "unclear" for v in answers.values()):
        return _done(state, answers, n, [("skip", None), ("bye", None)])
    new = {"phase": "confirm", "answers": answers, "tries": 0, "rounds": rounds}
    return {"state": new, "record": None, "say": _read_back(answers, n), "done": False}
