"""Template data generator. Run:  python gen_data.py --seed 1 --out data/pool.jsonl"""
import argparse
import hashlib
import json
import random
import re
from datetime import datetime, timedelta

from rules import (MONTHS, WEEKDAYS, decide, hhmm, period_hour, render, to_call, validate_spec)

NAMES = ["Sam", "Ali", "Zara", "Ayesha", "Hamza", "Usman", "Fatima", "Bilal", "Sara", "Ahmed"]
CITIES = ["Lahore", "Dubai", "Karachi", "London", "Islamabad", "Istanbul", "Multan", "Doha"]
PLACES = ["Lahore Fort", "Jinnah Park", "Liberty Market", "Sahiwal bus stand", "Faisal Mosque",
          "Allama Iqbal Airport", "University of Sahiwal", "Badshahi Mosque", "Gaddafi Stadium",
          "the nearest pharmacy", "Karachi", "Multan", "Packages Mall", "Anarkali Bazaar", "Murree"]
TITLES = ["dentist appointment", "lunch with Sam", "team meeting", "gym", "project review",
          "birthday party", "coffee with Zara", "haircut", "english class", "meeting with sir",
          "cricket practice", "iftar with family", "interview", "driving lesson", "study group",
          "call with the client", "bank visit", "car service", "friday prayers", "dinner with Ali"]
TASKS = ["call mom", "pick up the parcel", "submit the assignment", "water the plants",
         "take out the trash", "book the tickets", "pay the electricity bill", "charge the power bank",
         "buy groceries", "return the library book", "email the report", "renew the card"]
BODIES = ["I'll be late", "running 10 minutes late", "call me when you are free", "happy birthday!",
          "where are you?", "on my way", "see you at the gate", "did you eat yet?", "thanks for today",
          "I'm outside", "send me the notes please", "can we talk later?", "reached home safely"]
NOTES = ["buy milk and eggs", "wifi password is on the router", "idea: add a chart to the report",
         "parking is on level 2", "the exam is open book", "return the charger to Ali",
         "check the oil before the trip", "ask sir about the deadline", "book fair next month"]
LABELS = ["gym", "prayer", "class", "medicine", "bus", "meeting", "study"]
TIMER_LABELS = ["pasta", "tea", "laundry", "workout", "study", "egg", "rice"]
COUNTRIES = ["France", "Japan", "Brazil", "Egypt", "Canada"]

FAMILIES = []


def fam(name, group, weight):
    def deco(fn):
        FAMILIES.append((name, group, weight, fn))
        return fn
    return deco


# ---------- phrasing helpers ----------
SLANG = {"please": "pls", "tomorrow": "tmrw", "message": "msg", "appointment": "appt", "set": "st",
         "wake": "wke", "calendar": "calender", "reminder": "remindr"}


def mess(sk, rng):
    """Make a skeleton messy (typos, slang, lowercase). Placeholders are left alone."""
    out = []
    for p in re.split(r"(\{\w+\})", sk):
        if p.startswith("{"):
            out.append(p)
            continue
        words = p.split(" ")
        for i, w in enumerate(words):
            if w.lower() in SLANG and rng.random() < 0.5:
                words[i] = SLANG[w.lower()]
            elif len(w) > 4 and w.isalpha() and rng.random() < 0.25:
                j = rng.randrange(1, len(w) - 2)
                words[i] = w[:j] + w[j + 1] + w[j] + w[j + 2:]
        out.append(" ".join(words))
    s = "".join(out)
    if rng.random() < 0.5:
        s = s.lower()
    if rng.random() < 0.3:
        s = rng.choice(["pls ", "hey ", "ok ", "yo "]) + s
    if rng.random() < 0.4:
        s = s.rstrip(".?!")
    return s


def say(rng, options, messy, **fill):
    sk = rng.choice(options)
    if messy:
        sk = mess(sk, rng)
    return sk.format(**fill)


def ordn(n):
    return f"{n}{'th' if 11 <= n % 100 <= 13 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def rnd_hm(rng):
    h = rng.choice(list(range(5, 23)) * 3 + [0, 1, 2, 3, 4, 23])
    return h, rng.choice([0, 0, 0, 15, 30, 30, 45])


def t_exact(rng, h, m):
    h12, ap = h % 12 or 12, ("am" if h < 12 else "pm")
    mm = f":{m:02d}" if m else ""
    if (h, m) == (12, 0):
        opts = ["noon", "12 pm"]
    elif (h, m) == (0, 0):
        opts = ["midnight", "12 am"]
    else:
        opts = [f"{h12}{mm} {ap}", f"{h12}{mm}{ap}", f"{h12}{mm} {ap}"]
        if m == 30:
            opts.append(f"half past {h12} {ap}")
        if m == 15:
            opts.append(f"quarter past {h12} {ap}")
        if m == 45 and h % 12 != 11:
            opts.append(f"quarter to {h12 % 12 + 1} {ap}")
    if h >= 13 or h == 0:
        opts.append(f"{h:02d}:{m:02d}")
    if m == 0 and h >= 13:
        opts.append(f"{h}")
    return rng.choice(opts)


def t_bare(rng, h, m):
    opts = [f"{h}{f':{m:02d}' if m else ''}"]
    if m == 30:
        opts.append(f"half past {h}")
    if m == 15:
        opts.append(f"quarter past {h}")
    if m == 45:
        opts.append(f"quarter to {h % 12 + 1}")
    return rng.choice(opts)


PERIODS = {"morning": ("in the morning", [5, 6, 7, 8, 9, 10, 11]),
           "afternoon": ("in the afternoon", [12, 1, 2, 3, 4, 5]),
           "evening": ("in the evening", [5, 6, 7, 8, 9, 10, 11]),
           "night": ("at night", [6, 7, 8, 9, 10, 11, 12, 1, 2, 3, 4, 5])}


def dur_phrase(rng, s):
    h, rem = divmod(s, 3600)
    m, sec = divmod(rem, 60)
    if s == 1800:
        return rng.choice(["half an hour", "30 minutes", "30 min"])
    if s == 3600:
        return rng.choice(["an hour", "1 hour", "60 minutes"])
    if s == 5400:
        return rng.choice(["an hour and a half", "1 hour 30 minutes", "90 minutes"])
    parts = []
    for n, w in ((h, "hour"), (m, "minute"), (sec, "second")):
        if n:
            parts.append(f"{n} {w}" + ("s" if n > 1 else ""))
    full = " ".join(parts)
    short = (full.replace(" minutes", " min").replace(" minute", " min").replace(" seconds", " sec")
             .replace(" second", " sec").replace(" hours", " hr").replace(" hour", " hr"))
    return rng.choice([full, short])


def rand_when(rng, kinds):
    k = rng.choice(kinds)
    if k == "days":
        return {"k": k, "n": rng.randint(2, 10)}
    if k == "weekday":
        return {"k": k, "wd": rng.randrange(7)}
    if k == "daynum":
        return {"k": k, "n": rng.randint(1, 31)}
    if k == "monthday":
        return {"k": k, "m": rng.randint(1, 12), "d": rng.randint(1, 28)}
    return {"k": k}


def when_phrase(rng, w):
    k = w["k"]
    if k == "today":
        return "today"
    if k == "tomorrow":
        return "tomorrow"
    if k == "days":
        return f"in {w['n']} days"
    if k == "weekday":
        name = WEEKDAYS[w["wd"]]
        return rng.choice([name, f"next {name}", f"this {name}", f"on {name}"])
    if k == "daynum":
        return f"on the {ordn(w['n'])}"
    if k == "monthday":
        mon = MONTHS[w["m"] - 1]
        return rng.choice([f"on {mon} {w['d']}", f"on {w['d']} {mon}", f"on {mon.capitalize()} {ordn(w['d'])}"])
    if k == "past":
        return rng.choice(["yesterday", f"last {rng.choice(WEEKDAYS)}"])
    return rng.choice(["next week", "this weekend", "sometime next week", "one day"])


# ---------- scenario families ----------
ALARM_SK = ["set an alarm for {t}", "alarm at {t}", "wake me up at {t}", "set alarm {t}",
            "can you set an alarm for {t}", "i need an alarm at {t}", "wake me at {t}",
            "put an alarm on for {t}"]
TIMER_SK = ["set a timer for {d}", "timer for {d}", "start a timer for {d}", "countdown {d}",
            "set timer {d}", "can you set a timer for {d}"]
CAL_SK = ["schedule {title} {day} at {t}", "add {title} to my calendar {day} at {t}",
          "create an event {title} {day} at {t}", "put {title} on my calendar {day} at {t}",
          "calendar: {title}, {day} at {t}", "set up {title} {day} at {t}"]
CAL_NODAY_SK = ["put {title} on my calendar at {t}", "schedule {title} at {t}",
                "add {title} to my calendar at {t}", "create an event {title} at {t}"]


@fam("alarm_exact", "clear", 45)
def _(rng):
    h, m = rnd_hm(rng)
    spec = {"tool": "set_alarm", "time": {"mode": "exact", "h": h, "m": m}}
    return spec, lambda r, ms: say(r, ALARM_SK, ms, t=t_exact(r, h, m))


@fam("alarm_label", "clear", 12)
def _(rng):
    h, m = rnd_hm(rng)
    spec = {"tool": "set_alarm", "time": {"mode": "exact", "h": h, "m": m}}
    sk = ["set an alarm for {l} at {t}", "alarm for {l} at {t}", "{l} alarm at {t}"]
    return spec, lambda r, ms: say(r, sk, ms, l=r.choice(LABELS), t=t_exact(r, h, m))


@fam("alarm_period", "ambiguous_time", 25)
def _(rng):
    p = rng.choice(list(PERIODS))
    h, m = rng.choice(PERIODS[p][1]), rng.choice([0, 0, 30])
    spec = {"tool": "set_alarm", "time": {"mode": "exact", "h": period_hour(h, p), "m": m}}
    return spec, lambda r, ms: say(r, ALARM_SK, ms, t=f"{t_bare(r, h, m) if m == 0 else f'{h}:{m:02d}'} {PERIODS[p][0]}")


@fam("alarm_relative", "ambiguous_time", 30)
def _(rng):
    n = rng.choice([5, 10, 15, 20, 25, 30, 40, 45, 60, 90, 120, 150, 180, 240, 300])
    spec = {"tool": "set_alarm", "time": {"mode": "rel", "min": n}}
    sk = ["set an alarm in {d}", "alarm in {d}", "wake me in {d}", "wake me up in {d}",
          "set an alarm for {d} from now"]
    return spec, lambda r, ms: say(r, sk, ms, d=dur_phrase(r, n * 60))


@fam("alarm_day", "ambiguous_time", 30)
def _(rng):
    h, m = rnd_hm(rng)
    w = rand_when(rng, ["today", "tomorrow", "weekday", "weekday"])
    spec = {"tool": "set_alarm", "time": {"mode": "exact", "h": h, "m": m}, "when": w}
    sk = ["set an alarm {day} at {t}", "wake me up {day} at {t}", "alarm {day} at {t}"]
    return spec, lambda r, ms: say(r, sk, ms, day=when_phrase(r, w), t=t_exact(r, h, m))


@fam("timer", "clear", 30)
def _(rng):
    s = rng.choice([30, 45, 60, 90, 120, 135, 150, 180, 300, 420, 600, 900, 1200, 1500, 1800,
                    2700, 3600, 5400, 7200])
    spec = {"tool": "set_timer", "seconds": s}
    return spec, lambda r, ms: say(r, TIMER_SK, ms, d=dur_phrase(r, s))


@fam("timer_label", "clear", 10)
def _(rng):
    s = rng.choice([300, 600, 900, 1200, 1800, 2700])
    spec = {"tool": "set_timer", "seconds": s}
    sk = ["{l} timer for {d}", "set a {l} timer for {d}"]
    return spec, lambda r, ms: say(r, sk, ms, l=r.choice(TIMER_LABELS), d=dur_phrase(r, s))


@fam("timer_nounit", "ambiguous_time", 12)
def _(rng):
    n = rng.choice([1, 2, 3, 5, 7, 10, 15, 20, 25, 30, 45])
    spec = {"tool": "set_timer", "seconds": n * 60}
    sk = ["timer for {n}", "set a timer for {n}", "timer {n}"]
    return spec, lambda r, ms: say(r, sk, ms, n=n)


@fam("calendar_full", "clear", 55)
def _(rng):
    title, (h, m) = rng.choice(TITLES), rnd_hm(rng)
    w = rand_when(rng, ["today", "tomorrow", "tomorrow", "days"])
    spec = {"tool": "create_calendar_event", "title": title, "when": w, "time": {"mode": "exact", "h": h, "m": m}}
    return spec, lambda r, ms: say(r, CAL_SK, ms, title=title, day=when_phrase(r, w), t=t_exact(r, h, m))


@fam("calendar_dates", "ambiguous_time", 55)
def _(rng):
    title, (h, m) = rng.choice(TITLES), rnd_hm(rng)
    w = rand_when(rng, ["weekday", "weekday", "daynum", "monthday"])
    spec = {"tool": "create_calendar_event", "title": title, "when": w, "time": {"mode": "exact", "h": h, "m": m}}
    return spec, lambda r, ms: say(r, CAL_SK, ms, title=title, day=when_phrase(r, w), t=t_exact(r, h, m))


@fam("calendar_no_day", "ambiguous_time", 35)
def _(rng):
    title, (h, m) = rng.choice(TITLES), rnd_hm(rng)
    spec = {"tool": "create_calendar_event", "title": title, "time": {"mode": "exact", "h": h, "m": m}}
    return spec, lambda r, ms: say(r, CAL_NODAY_SK, ms, title=title, t=t_exact(r, h, m))


REMIND_SK = ["remind me to {x} {day} at {t}", "remember to {x} {day} at {t}",
             "reminder to {x} {day} at {t}", "remind me {day} at {t} to {x}"]


@fam("reminder", "clear", 45)
def _(rng):
    x, (h, m) = rng.choice(TASKS), rnd_hm(rng)
    w = rand_when(rng, ["today", "tomorrow", "weekday"])
    spec = {"tool": "create_calendar_event", "title": x, "when": w, "time": {"mode": "exact", "h": h, "m": m}}
    return spec, lambda r, ms: say(r, REMIND_SK, ms, x=x, day=when_phrase(r, w), t=t_exact(r, h, m))


@fam("text", "clear", 40)
def _(rng):
    b = rng.choice(BODIES)
    spec = {"tool": "draft_text", "body": b}
    sk = ["text: {b}", "send a text saying {b}", "draft a message saying {b}", "message: {b}",
          "write a text that says {b}", "text saying {b}", "text {n} saying {b}", "message {n}: {b}"]
    return spec, lambda r, ms: say(r, sk, ms, b=b, n=r.choice(NAMES))


@fam("note", "clear", 45)
def _(rng):
    x = rng.choice(NOTES)
    spec = {"tool": "add_note", "text": x}
    sk = ["note: {x}", "write down {x}", "add a note {x}", "remember that {x}", "make a note that {x}",
          "save a note: {x}", "note down {x}"]
    return spec, lambda r, ms: say(r, sk, ms, x=x)


@fam("todo", "clear", 45)
def _(rng):
    x = rng.choice(TASKS)
    spec = {"tool": "add_todo", "text": x}
    sk = ["add {x} to my to-do list", "to-do: {x}", "add task {x}", "todo {x}",
          "put {x} on my todo list", "add {x} to my tasks"]
    return spec, lambda r, ms: say(r, sk, ms, x=x)


@fam("map_place", "clear", 40)
def _(rng):
    p = rng.choice(PLACES)
    spec = {"tool": "show_on_map", "query": p, "mode": "place"}
    sk = ["show {p} on the map", "where is {p}", "find {p} on the map", "open {p} on the map",
          "map of {p}", "show me {p} on the map", "locate {p}"]
    return spec, lambda r, ms: say(r, sk, ms, p=p)


@fam("map_directions", "clear", 45)
def _(rng):
    p = rng.choice(PLACES)
    spec = {"tool": "show_on_map", "query": p, "mode": "directions"}
    sk = ["navigate to {p}", "directions to {p}", "how do i get to {p}", "route to {p}",
          "take me to {p}", "get me to {p}", "i want to go to {p}"]
    return spec, lambda r, ms: say(r, sk, ms, p=p)


# ----- ask families -----
@fam("ask_alarm_bare", "ambiguous_time", 30)
def _(rng):
    h, m = rng.randint(1, 12), rng.choice([0, 0, 15, 30, 45])
    spec = {"tool": "set_alarm", "time": {"mode": "bare", "h": h, "m": m}}
    return spec, lambda r, ms: say(r, ALARM_SK, ms, t=t_bare(r, h, m))


@fam("ask_cal_ampm", "ambiguous_time", 40)
def _(rng):
    title, h, m = rng.choice(TITLES), rng.randint(1, 12), rng.choice([0, 0, 30])
    w = rng.choice([None, rand_when(rng, ["today", "tomorrow", "weekday"])])
    spec = {"tool": "create_calendar_event", "title": title, "time": {"mode": "bare", "h": h, "m": m}}
    if w:
        spec["when"] = w
        return spec, lambda r, ms: say(r, CAL_SK, ms, title=title, day=when_phrase(r, w), t=t_bare(r, h, m))
    return spec, lambda r, ms: say(r, CAL_NODAY_SK, ms, title=title, t=t_bare(r, h, m))


@fam("ask_cal_bad_date", "ambiguous_time", 30)
def _(rng):
    title, (h, m) = rng.choice(TITLES), rnd_hm(rng)
    w = rand_when(rng, ["past", "vague"])
    spec = {"tool": "create_calendar_event", "title": title, "when": w, "time": {"mode": "exact", "h": h, "m": m}}
    return spec, lambda r, ms: say(r, CAL_SK, ms, title=title, day=when_phrase(r, w), t=t_exact(r, h, m))


@fam("ask_cal_period", "ambiguous_time", 20)
def _(rng):
    title, p = rng.choice(TITLES), rng.choice(["morning", "afternoon", "evening"])
    w = rand_when(rng, ["today", "tomorrow", "weekday"])
    spec = {"tool": "create_calendar_event", "title": title, "when": w, "time": {"mode": "vague"}}
    sk = ["schedule {title} {day} in the {p}", "put {title} on my calendar {day} in the {p}"]
    return spec, lambda r, ms: say(r, sk, ms, title=title, day=when_phrase(r, w), p=p)


@fam("ask_cal_notitle", "missing_detail", 20)
def _(rng):
    h, m = rnd_hm(rng)
    w = rng.choice([None, rand_when(rng, ["today", "tomorrow", "weekday"])])
    spec = {"tool": "create_calendar_event", "time": {"mode": "exact", "h": h, "m": m}}
    if w:
        spec["when"] = w
        sk = ["create a calendar event {day} at {t}", "add an event {day} at {t}",
              "new calendar event {day} at {t}"]
        return spec, lambda r, ms: say(r, sk, ms, day=when_phrase(r, w), t=t_exact(r, h, m))
    sk = ["create a calendar event at {t}", "add an event at {t}", "new calendar event at {t}"]
    return spec, lambda r, ms: say(r, sk, ms, t=t_exact(r, h, m))


@fam("ask_cal_nodate_notime", "missing_detail", 25)
def _(rng):
    title = rng.choice(TITLES)
    spec = {"tool": "create_calendar_event", "title": title}
    sk = ["put {title} on my calendar", "add {title} to my calendar", "schedule {title}", "create an event {title}"]
    return spec, lambda r, ms: say(r, sk, ms, title=title)


@fam("ask_cal_notime", "missing_detail", 25)
def _(rng):
    title, w = rng.choice(TITLES), rand_when(rng, ["today", "tomorrow", "weekday", "days"])
    spec = {"tool": "create_calendar_event", "title": title, "when": w}
    sk = ["schedule {title} {day}", "add {title} to my calendar {day}", "put {title} on my calendar {day}"]
    return spec, lambda r, ms: say(r, sk, ms, title=title, day=when_phrase(r, w))


@fam("ask_reminder_nowhen", "missing_detail", 25)
def _(rng):
    x = rng.choice(TASKS)
    spec = {"tool": "create_calendar_event", "title": x}
    sk = ["remind me to {x}", "remember to {x}", "reminder to {x}", "set a reminder to {x}"]
    return spec, lambda r, ms: say(r, sk, ms, x=x)


@fam("ask_reminder_notime", "missing_detail", 25)
def _(rng):
    x, w = rng.choice(TASKS), rand_when(rng, ["today", "tomorrow", "weekday"])
    spec = {"tool": "create_calendar_event", "title": x, "when": w}
    sk = ["remind me to {x} {day}", "remember to {x} {day}", "reminder to {x} {day}"]
    return spec, lambda r, ms: say(r, sk, ms, x=x, day=when_phrase(r, w))


def trivial(name, group, spec, requests):
    """A family with few scenarios: every request string is its own scenario."""
    @fam(name, group, len(requests))
    def _(rng):
        req = rng.choice(requests)
        return {**spec, "_s": req}, lambda r, ms: mess(req, r) if ms else req


trivial("ask_alarm_none", "missing_detail", {"tool": "set_alarm", "time": {"mode": "none"}},
        ["set an alarm", "wake me up", "i need an alarm", "alarm please", "set alarm", "can you set an alarm"])
trivial("ask_alarm_vague", "ambiguous_time", {"tool": "set_alarm", "time": {"mode": "vague"}},
        ["set an alarm for later", "wake me up later", "alarm for sometime later", "set an alarm in the afternoon"])
trivial("ask_timer_none", "missing_detail", {"tool": "set_timer"},
        ["set a timer", "start a timer", "timer please", "i need a timer", "set a countdown"])
trivial("ask_text_none", "missing_detail", {"tool": "draft_text"},
        ["send a text", "draft a message", "write a text message", "send a message", "text Sam", "message Ayesha"])
trivial("ask_note_none", "missing_detail", {"tool": "add_note"},
        ["add a note", "make a note", "write a note", "take a note", "new note"])
trivial("ask_todo_none", "missing_detail", {"tool": "add_todo"},
        ["add a to-do", "add a task", "new to-do", "add to my todo list"])
trivial("ask_remind_none", "missing_detail", {"tool": "create_calendar_event"},
        ["remind me", "set a reminder", "create a reminder"])
trivial("ask_map_place", "missing_detail", {"tool": "show_on_map", "mode": "place"},
        ["show it on the map", "show me the map", "open the map", "where is it"])
trivial("ask_map_route", "missing_detail", {"tool": "show_on_map", "mode": "directions"},
        ["navigate", "give me directions", "take me there", "how do i get there"])

# ----- decline families -----
NO_TOOL = ["book me a flight to {c}", "book a hotel in {c}", "order a pizza", "call {n}", "phone {n}",
           "email {n} the report", "send an email to {n}", "whatsapp {n} hi", "what's the weather in {c}",
           "will it rain tomorrow", "what is the capital of {k}", "who won the cricket match",
           "translate good morning to french", "tell me a joke", "hello", "thanks", "good morning",
           "i'm so tired today", "i have an exam tomorrow", "how far is {c}", "what time is it in {c}",
           "play some music", "turn on the flashlight", "turn off wifi", "take a photo", "cancel my alarm",
           "delete all my notes", "what's on my calendar tomorrow", "show my to-do list",
           "read my last message", "clear my history", "remove the 7 am alarm", "list my notes",
           "what alarms do i have", "mark {x} as done", "cancel my {t}", "delete the {t} event",
           "call an uber to {p}", "order food", "set my wallpaper", "how are you", "who are you",
           "what is 15 times 12", "increase the volume", "open instagram", "post this on facebook"]


@fam("no_tool", "unsupported", 125)
def _(rng):
    sk = rng.choice(NO_TOOL)
    fill = dict(c=rng.choice(CITIES), n=rng.choice(NAMES), k=rng.choice(COUNTRIES), x=rng.choice(TASKS),
                t=rng.choice(TITLES), p=rng.choice(PLACES))
    return ({"decline": "no_tool", "_s": sk.format(**fill)},
            lambda r, ms: (mess(sk, r) if ms else sk).format(**fill))


def decline_family(name, weight, templates):
    @fam(name, "unsupported", weight)
    def _(rng):
        sk = rng.choice(templates)
        fill = dict(t=None, n=rng.choice(NAMES), title=rng.choice(TITLES), x=rng.choice(TASKS),
                    p=rng.choice(PLACES), b=rng.choice(BODIES), wd=rng.choice(WEEKDAYS))
        h, m = rnd_hm(rng)
        dur = rng.choice([300, 600, 900, 1800])
        return ({"decline": "unsupported_feature", "_s": f"{sk}|{fill['n']}|{fill['title']}|{fill['x']}|{h}{m}|{dur}"},
                lambda r, ms: (mess(sk, r) if ms else sk).format(
                    **{**fill, "t": t_exact(r, h, m), "d": dur_phrase(r, dur)}))


decline_family("unsup_repeat_alarm", 25, ["set an alarm every weekday at {t}", "wake me up every day at {t}",
                                          "alarm every morning at {t}", "repeat alarm daily at {t}",
                                          "set a recurring alarm for {t}", "alarm every {wd} at {t}"])
decline_family("unsup_repeat_event", 25, ["{title} every {wd} at {t}", "schedule {title} every {wd} at {t}",
                                          "add {title} daily at {t} to my calendar",
                                          "create a weekly event {title} at {t}"])
decline_family("unsup_invite", 25, ["invite {n} to {title}", "invite {n} to {title} tomorrow at {t}",
                                    "schedule {title} and invite {n}", "send {n} an invite for {title}"])
decline_family("unsup_location", 25, ["remind me to {x} when i get home", "remind me to {x} when i reach {p}",
                                      "remind me to {x} when i leave the office", "remind me to {x} when i am near {p}"])
decline_family("unsup_multi", 30, ["set an alarm for {t} and text {n} {b}", "set a timer for {d} and add {x} to my todo list",
                                   "add {x} to my todo list and set an alarm for {t}",
                                   "text {n} {b} and remind me to {x} tomorrow at {t}",
                                   "note that {x} and set a timer for {d}", "show {p} on the map and text {n} {b}"])


@fam("unsup_alarm_long", "unsupported", 6)
def _(rng):
    hrs = rng.choice([24, 30, 36, 48, 72])
    spec = {"tool": "set_alarm", "time": {"mode": "rel", "min": hrs * 60}}
    sk = ["set an alarm in {h} hours", "wake me up in {h} hours", "alarm for {h} hours from now"]
    return spec, lambda r, ms: say(r, sk, ms, h=hrs)

@fam("cal_verbless", "ambiguous_time", 40)
def _(rng):
    title, (h, m) = rng.choice(TITLES), rnd_hm(rng)
    w = rng.choice([None, rand_when(rng, ["today", "tomorrow", "weekday"])])
    spec = {"tool": "create_calendar_event", "title": title, "time": {"mode": "exact", "h": h, "m": m}, "_s": "verbless"}
    if w:
        spec["when"] = w
        sk = ["{title} {day} at {t}", "{title}, {day} at {t}"]
        return spec, lambda r, ms: say(r, sk, ms, title=title, day=when_phrase(r, w), t=t_exact(r, h, m))
    sk = ["{title} at {t}", "{title}, {t}"]
    return spec, lambda r, ms: say(r, sk, ms, title=title, t=t_exact(r, h, m))


@fam("cal_verbless_bare", "ambiguous_time", 25)
def _(rng):
    title, h, m = rng.choice(TITLES), rng.randint(1, 12), rng.choice([0, 0, 30])
    w = rng.choice([None, rand_when(rng, ["today", "tomorrow", "weekday"])])
    spec = {"tool": "create_calendar_event", "title": title, "time": {"mode": "bare", "h": h, "m": m}, "_s": "verbless"}
    if w:
        spec["when"] = w
        sk = ["{title} {day} at {t}", "{title}, {day} at {t}"]
        return spec, lambda r, ms: say(r, sk, ms, title=title, day=when_phrase(r, w), t=t_bare(r, h, m))
    sk = ["{title} at {t}", "{title}, {t}"]
    return spec, lambda r, ms: say(r, sk, ms, title=title, t=t_bare(r, h, m))


trivial("decline_add_nothing", "unsupported", {"decline": "no_tool"},
        ["add milk", "add eggs and bread", "add dentist", "add call mom", "add sugar"])

# ---------- build ----------
def scen_id(spec):
    return hashlib.md5(json.dumps(spec, sort_keys=True).encode()).hexdigest()[:10]


def rand_now(rng):
    t = datetime(2026, 1, 1) + timedelta(days=rng.randrange(540), hours=rng.randrange(24),
                                         minutes=rng.randrange(60), seconds=rng.randrange(60))
    return t


def make_item(idx, family, group, spec, sid, req, now, messy):
    gold = decide(spec, now)
    call = to_call(gold)
    g = "messy" if (messy and group == "clear" and gold["type"] == "act") else group
    return {"id": idx, "family": family, "scenario": sid, "group": g, "request": req,
            "now": now.isoformat(timespec="seconds"), "gold": gold, "call": call, "target": render(call)}


def build(seed=1, scale=1.0, variants=3):
    rng, seen, out = random.Random(seed), set(), []
    for name, group, weight, fn in FAMILIES:
        target, made, tries = max(1, round(weight * scale)), 0, 0
        while made < target and tries < target * 30:
            tries += 1
            spec, make = fn(rng)
            err = validate_spec(spec)
            assert err is None, (name, err, spec)
            sid = scen_id(spec)
            if sid in seen:
                continue
            seen.add(sid)
            made += 1
            reqs = set()
            for v in range(variants):
                messy = v == variants - 1
                req = make(rng, messy)
                if req in reqs:
                    continue
                reqs.add(req)
                out.append(make_item(f"d{len(out):05d}", name, group, spec, sid, req, rand_now(rng), messy))
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--scale", type=float, default=1.0)
    ap.add_argument("--out", default="data/pool.jsonl")
    a = ap.parse_args()
    items = build(a.seed, a.scale)
    with open(a.out, "w", encoding="utf-8") as f:
        for it in items:
            f.write(json.dumps(it, ensure_ascii=False) + "\n")
    kinds = {}
    for it in items:
        kinds[it["gold"]["type"]] = kinds.get(it["gold"]["type"], 0) + 1
    print(f"wrote {len(items)} examples to {a.out}", kinds)