"""Nudge labeling rules (v2) as code. Used by the generator, the test drafter and the checks."""
from datetime import date, timedelta

from contract import SPEC, REASONS

WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
MONTHS = ["january", "february", "march", "april", "may", "june", "july", "august",
          "september", "october", "november", "december"]


# ---------- dates and times ----------
def next_weekday(now, wd):
    """First such weekday after today (0 = Monday)."""
    d = (wd - now.weekday()) % 7 or 7
    return (now + timedelta(days=d)).date()


def next_daynum(now, n):
    """Next such day of the month after today; skips months that do not have it."""
    for i in range(14):
        y = now.year + (now.month - 1 + i) // 12
        m = (now.month - 1 + i) % 12 + 1
        try:
            c = date(y, m, n)
        except ValueError:
            continue
        if c > now.date():
            return c


def month_day(now, m, d):
    """This year if the date is today or still ahead, otherwise next year."""
    c = date(now.year, m, d)
    return c if c >= now.date() else date(now.year + 1, m, d)


def resolve_when(w, now):
    """A 'when' spec to a date. Past and vague dates give None (the model must ask)."""
    k = w["k"]
    if k == "today":
        return now.date()
    if k == "tomorrow":
        return now.date() + timedelta(days=1)
    if k == "days":
        return now.date() + timedelta(days=w["n"])
    if k == "weekday":
        return next_weekday(now, w["wd"])
    if k == "daynum":
        return next_daynum(now, w["n"])
    if k == "monthday":
        return month_day(now, w["m"], w["d"])
    return None


def next_occurrence(now, h, m):
    """Date of the next time this clock time occurs (today only if still ahead)."""
    c = now.replace(hour=h, minute=m, second=0, microsecond=0)
    return (c if c > now else c + timedelta(days=1)).date()


def to24(h, ap):
    return h % 12 + (12 if ap == "pm" else 0)


def period_hour(h, period):
    """Hour 1-12 plus a period word to a 24-hour hour."""
    if period == "morning":
        return to24(h, "am")
    if period in ("afternoon", "evening"):
        return to24(h, "pm")
    return to24(h, "pm") if 6 <= h <= 11 else to24(h, "am")  # "at night"


def hhmm(h, m):
    return f"{h:02d}:{m:02d}"


# ---------- the labeling rules ----------
def decide(s, now):
    """s is a spec (meaning of a request). Returns the gold answer for the given 'now'."""
    if "decline" in s:
        return {"type": "decline", "reason": s["decline"]}
    tool = s["tool"]
    t = s.get("time") or {"mode": "none"}
    w = s.get("when")
    d = resolve_when(w, now) if w else None

    def ask(field, known):
        return {"type": "ask", "tool": tool, "field": field, "known": known}

    def act(args):
        return {"type": "act", "tool": tool, "args": args}

    if tool == "set_alarm":
        if t["mode"] == "rel":
            if t["min"] >= 1440:
                return {"type": "decline", "reason": "unsupported_feature"}
            at = now.replace(second=0, microsecond=0) + timedelta(minutes=t["min"])
            return act({"time": at.strftime("%H:%M")})
        if t["mode"] == "exact":
            if w and d != next_occurrence(now, t["h"], t["m"]):
                return {"type": "decline", "reason": "unsupported_feature"}
            return act({"time": hhmm(t["h"], t["m"])})
        if t["mode"] == "bare":
            return ask("ampm", {"time": hhmm(t["h"], t["m"])})
        return ask("time", {})

    if tool == "set_timer":
        return act({"seconds": s["seconds"]}) if s.get("seconds") else ask("seconds", {})

    if tool == "create_calendar_event":
        title = s.get("title")
        known = {}
        if title:
            known["title"] = title
        if d:
            known["date"] = d.isoformat()
        if t["mode"] in ("exact", "bare"):
            known["time"] = hhmm(t["h"], t["m"])  # bare: the 12-hour reading
        if not title:
            return ask("title", known)
        if t["mode"] == "bare":
            return ask("ampm", known)
        if t["mode"] == "exact":
            if d is None:
                if w is not None:
                    return ask("date", known)
                d = next_occurrence(now, t["h"], t["m"])
            return act({"title": title, "date": d.isoformat(), "time": known["time"]})
        if d is None:
            return ask("date", known)
        return ask("time", known)

    field = {"draft_text": "body", "add_note": "text", "add_todo": "text", "show_on_map": "query"}[tool]
    known = {"mode": s["mode"]} if tool == "show_on_map" else {}
    if not s.get(field):
        return ask(field, known)
    args = {field: s[field]}
    if tool == "show_on_map":
        args["mode"] = s["mode"]
    return act(args)


# ---------- model output text ----------
def to_call(g):
    if g["type"] == "act":
        return {"name": g["tool"], "arguments": dict(g["args"])}
    if g["type"] == "ask":
        return {"name": "ask", "arguments": {"tool": g["tool"], "field": g["field"], **g["known"]}}
    return {"name": "decline", "arguments": {"reason": g["reason"]}}


def render(call):
    """The exact text the model should output (keys sorted)."""
    parts = []
    for k, v in sorted(call["arguments"].items()):
        parts.append(f"{k}:<escape>{v}<escape>" if isinstance(v, str) else f"{k}:{v}")
    return "<start_function_call>call:" + call["name"] + "{" + ",".join(parts) + "}<end_function_call>"


# ---------- spec validation (for LLM-drafted items) ----------
_KEYS = {"tool", "time", "when", "title", "body", "text", "query", "mode", "seconds", "decline", "_s"}
_WHEN = {"today": [], "tomorrow": [], "days": ["n"], "weekday": ["wd"], "daynum": ["n"],
         "monthday": ["m", "d"], "past": [], "vague": []}


def validate_spec(s):
    """Returns an error string, or None when the spec is fine."""
    if not isinstance(s, dict) or set(s) - _KEYS:
        return "unknown keys"
    if "decline" in s:
        return None if s["decline"] in REASONS else "bad decline reason"
    if s.get("tool") not in SPEC:
        return "bad tool"
    for k in ("title", "body", "text", "query"):
        v = s.get(k)
        if v is not None and (not isinstance(v, str) or not v.strip() or len(v) > 120 or any(c in v for c in "<>{}")):
            return f"bad {k}"
    if s["tool"] == "show_on_map" and s.get("mode") not in ("place", "directions"):
        return "bad mode"
    sec = s.get("seconds")
    if sec is not None and (not isinstance(sec, int) or isinstance(sec, bool) or not 1 <= sec <= 86400):
        return "bad seconds"
    t = s.get("time")
    if t is not None:
        mode = t.get("mode")
        if mode in ("exact", "bare"):
            lo, hi = (0, 23) if mode == "exact" else (1, 12)
            if not (isinstance(t.get("h"), int) and lo <= t["h"] <= hi and t.get("m") in range(60)):
                return "bad time"
        elif mode == "rel":
            if not (isinstance(t.get("min"), int) and t["min"] >= 1):
                return "bad time"
        elif mode not in ("none", "vague"):
            return "bad time mode"
    w = s.get("when")
    if w is not None:
        if w.get("k") not in _WHEN or any(not isinstance(w.get(f), int) for f in _WHEN[w["k"]]):
            return "bad when"
        if w["k"] == "weekday" and w["wd"] not in range(7):
            return "bad weekday"
        if w["k"] == "daynum" and w["n"] not in range(1, 32):
            return "bad day number"
        if w["k"] == "monthday":
            try:
                date(2028, w["m"], w["d"])
            except ValueError:
                return "bad month/day"
    return None