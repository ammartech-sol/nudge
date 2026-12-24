"""LLM helpers (DeepSeek API).
   python llm_tools.py paraphrase [N]      rewrite N training requests (default 300)
   python llm_tools.py draft-test          draft test candidates for all five groups
Needs the environment variable DEEPSEEK_API_KEY."""
import json
import os
import random
import re
import sys
import time
import urllib.request
from datetime import datetime

from data_tools import norm_req, read, write
from gen_data import rand_now
from rules import decide, render, to_call, validate_spec

API_URL = "https://api.deepseek.com/chat/completions"
MODEL = "deepseek-flash"  # model names change; check api-docs.deepseek.com if the API says model not found


def ask_llm(prompt):
    key = os.environ.get("DEEPSEEK_API_KEY")
    if not key:
        sys.exit("Set DEEPSEEK_API_KEY first (see the doc).")
    body = json.dumps({"model": MODEL, "temperature": 1.0,
                       "messages": [{"role": "user", "content": prompt}]}).encode()
    req = urllib.request.Request(API_URL, data=body, headers={
        "Content-Type": "application/json", "Authorization": f"Bearer {key}"})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=180) as r:
                return json.loads(r.read())["choices"][0]["message"]["content"]
        except Exception as e:  # network or API error
            print("API error, retrying in 5 s:", e)
            time.sleep(5)
    sys.exit("The API failed 3 times. Check your key, balance and the model name at the top of this file.")


def json_lines(text):
    out = []
    for line in text.splitlines():
        line = line.strip().strip("`")
        if line.startswith("{"):
            try:
                out.append(json.loads(line))
            except ValueError:
                pass
    return out


# ---------- paraphrase ----------
KEEP = set("monday tuesday wednesday thursday friday saturday sunday january february march april may june july "
           "august september october november december today tomorrow tonight yesterday next last noon midnight "
           "morning afternoon evening night am pm every daily weekly weekday weekend half quarter".split())
TOOL_WORDS = {"alarm", "timer", "calendar", "note", "todo", "map", "remind", "reminder", "event", "directions"}
PARA_PROMPT = """You rewrite short phone-assistant requests. For each numbered request write 2 different rewrites with exactly the same meaning.
Rules:
- Keep every number, time, day name, date, name, place and task word exactly as written. Keep am and pm wherever the original has them.
- Never add or remove information. Do not turn a request into a different kind of request.
- Change only the wording around those parts: casual, polite, slang, typos, word order, filler words.
- English only.
Answer with one JSON object per line and nothing else, like: {"n": 1, "rewrites": ["...", "..."]}

Requests:
"""


def words(s):
    return set(re.findall(r"[a-z']+", s.lower()))


def keeps_meaning(orig, new, gold):
    if not 2 <= len(new) <= 200 or norm_req(new) == norm_req(orig):
        return False
    if set(re.findall(r"\d+", orig)) - set(re.findall(r"\d+", new)):
        return False
    if (words(orig) & KEEP) - words(new):
        return False
    if gold["type"] == "act":
        for k, v in gold["args"].items():
            if k in ("title", "body", "text", "query") and v.lower() not in new.lower():
                return False
    if gold["type"] == "decline" and (words(new) & TOOL_WORDS) - words(orig):
        return False
    return True


def cmd_paraphrase(n="300"):
    train = read("data/train.jsonl")
    rng = random.Random(1)
    src = rng.sample(train, min(int(n), len(train)))
    made, bad = [], 0
    for i in range(0, len(src), 20):
        batch = src[i:i + 20]
        prompt = PARA_PROMPT + "\n".join(f"{k + 1}. {r['request']}" for k, r in enumerate(batch))
        for obj in json_lines(ask_llm(prompt)):
            try:
                r = batch[int(obj["n"]) - 1]
            except (KeyError, ValueError, IndexError, TypeError):
                continue
            for new in obj.get("rewrites", [])[:2]:
                if isinstance(new, str) and keeps_meaning(r["request"], new.strip(), r["gold"]):
                    made.append({**r, "id": f"p{len(made):05d}", "request": new.strip(), "origin": "llm", "source": r["id"]})
                else:
                    bad += 1
        print(f"batch {i // 20 + 1}: {len(made)} kept so far, {bad} rejected")
    write("data/train_llm.jsonl", made)
    write("data/train_full.jsonl", train + made)


# ---------- draft test candidates ----------
SPEC_HELP = """SPEC FORMAT. Each item has a request and a "spec" that describes what the request MEANS (you do not compute the answer):
{"tool": "set_alarm" | "set_timer" | "create_calendar_event" | "draft_text" | "add_note" | "add_todo" | "show_on_map",
 "time": {"mode":"exact","h":0-23,"m":0-59}  when the user gave am/pm, 24-hour time, noon, midnight, or a period word like "6 in the evening" (give the final 24-hour hour)
         {"mode":"bare","h":1-12,"m":0-59}   when the user gave only a bare hour like "at 6" or "half past 6" (the 12-hour reading)
         {"mode":"rel","min":N}              set_alarm only: "in 30 minutes", "in 2 hours"
         {"mode":"none"}                     no time given at all
         {"mode":"vague"}                    "later", "in the afternoon" with no hour
 "when": {"k":"today"} | {"k":"tomorrow"} | {"k":"days","n":3} | {"k":"weekday","wd":0-6 with Monday=0} | {"k":"daynum","n":20} | {"k":"monthday","m":12,"d":20} | {"k":"past"} (yesterday, last friday) | {"k":"vague"} (next week, this weekend)
         leave "when" out if the request names no day
 "title" (calendar events, set_alarm never), "body" (draft_text), "text" (add_note, add_todo), "query" (show_on_map): the words copied exactly from the request; leave out if the user did not give them
 "mode": "place" (show, find, where is) or "directions" (navigate, route, how do I get to, take me to) for show_on_map
 "seconds": integer, set_timer only; leave out if no length was given}
For requests that must be declined use only {"decline": "no_tool"} (nothing fits) or {"decline": "unsupported_feature"} (a tool fits but cannot do part of it).
Never put in the spec anything the user did not say. Do not work out dates."""

GROUP_HELP = {
    "clear": "Clear, complete requests that should simply be done. Spread them over all 7 tools. Every needed detail is stated and unambiguous (am/pm given, day given or implied by the rules).",
    "messy": "Requests that should be done, but written messily: typos, slang, no capitals, no punctuation, filler words, odd word order. The meaning must still be clear. Spread over all 7 tools.",
    "missing_detail": "Requests where one tool clearly fits but a needed detail is missing, so the app must ask: no text for a note or message, no timer length, no place, no event title, no time at all, no date. Leave the missing field out of the spec.",
    "unsupported": "Requests that must be declined. Half: nothing fits (flights, calls, email, WhatsApp, weather, questions, chat, statements, cancel/delete/read/list requests). Half: a tool fits but cannot do part of it (repeating alarms or events, inviting people, location reminders, several actions in one request, alarms more than 24 hours away).",
    "ambiguous_time": "Requests that hinge on time or date rules: bare hours like 'at 6', half past / quarter to, period words (in the morning, at night), relative alarms, weekday names, next friday, the 20th, Dec 20, events with a time but no day, vague or past dates, timers with no unit, an alarm for a named day.",
}
DEFAULT_COUNTS = {"clear": 70, "messy": 46, "missing_detail": 58, "unsupported": 92, "ambiguous_time": 80}


def draft_prompt(group, k, labeling_rules):
    return f"""You are helping build a test set for a phone assistant called Nudge. Write {k} NEW English requests that a real user might type, with a spec for each.

LABELING RULES (follow them exactly):
{labeling_rules}

{SPEC_HELP}

WHAT TO WRITE NOW: {GROUP_HELP[group]}

Vary the wording a lot: different verbs, sentence shapes and lengths. Use realistic names, places and tasks (Pakistan is fine). Do not number the items.
Answer with one JSON object per line and nothing else, like:
{{"request": "wake me up at 7 am", "spec": {{"tool": "set_alarm", "time": {{"mode": "exact", "h": 7, "m": 0}}}}}}
{{"request": "book me a flight to dubai", "spec": {{"decline": "no_tool"}}}}"""


def accept(group, gold):
    t = gold["type"]
    if group in ("clear", "messy"):
        return t == "act"
    if group == "missing_detail":
        return t == "ask"
    if group == "unsupported":
        return t == "decline"
    return True


def cmd_draft_test():
    rules = open("labeling_rules.md", encoding="utf-8").read()
    rng = random.Random(11)
    seen = {norm_req(r["request"]) for p in ("data/train.jsonl", "data/dev.jsonl") for r in read(p)}
    out = []
    for group, want in DEFAULT_COUNTS.items():
        got, calls = 0, 0
        while got < want and calls < 12:
            calls += 1
            for obj in json_lines(ask_llm(draft_prompt(group, 25, rules))):
                req, spec = obj.get("request"), obj.get("spec")
                if not isinstance(req, str) or not 2 <= len(req) <= 200 or validate_spec(spec) is not None:
                    continue
                key = norm_req(req)
                if key in seen:
                    continue
                now = rand_now(rng)
                gold = decide(spec, now)
                if not accept(group, gold):
                    continue
                seen.add(key)
                call = to_call(gold)
                out.append({"id": f"c-{group[:3]}-{got:03d}", "group": group, "request": req.strip(),
                            "now": now.isoformat(timespec="seconds"), "gold": gold, "call": call,
                            "target": render(call), "origin": "llm"})
                got += 1
                if got >= want:
                    break
            print(f"{group}: {got}/{want}")
    write("data/test_cands.jsonl", out)


if __name__ == "__main__":
    cmds = {"paraphrase": cmd_paraphrase, "draft-test": cmd_draft_test}
    if len(sys.argv) < 2 or sys.argv[1] not in cmds:
        sys.exit("commands: paraphrase, draft-test")
    cmds[sys.argv[1]](*sys.argv[2:])