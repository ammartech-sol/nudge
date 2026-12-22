"""Data tools.  python data_tools.py <command> ...   (run  python data_tools.py  to see the commands)"""
import csv
import hashlib
import json
import os
import random
import re
import sys
from collections import Counter, defaultdict
from datetime import date, datetime

from contract import SPEC, REASONS
from gen_data import rand_now
from rules import render, to_call
from scorer import NORM, parse, score_item

GROUPS = ["clear", "messy", "missing_detail", "unsupported", "ambiguous_time"]


def read(path):
    with open(path, encoding="utf-8") as f:
        return [json.loads(l) for l in f if l.strip()]


def write(path, rows):
    with open(path, "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"wrote {len(rows)} rows to {path}")


def norm_req(s):
    return re.sub(r"[^a-z0-9 ]", "", re.sub(r"\s+", " ", s.lower())).strip()


def stats(rows, name):
    t = Counter(r["gold"]["type"] for r in rows)
    g = Counter(r["group"] for r in rows)
    non = (t["ask"] + t["decline"]) / max(1, len(rows))
    print(f"{name}: {len(rows)} items | {dict(t)} | should-not-act {non:.0%} | {dict(g)}")


# ---------- split ----------
def cmd_split(pool, dev_frac="0.15", seed="1"):
    rows = read(pool)
    rng = random.Random(int(seed))
    fam_of, by_fam = {}, defaultdict(list)
    for r in rows:
        if r["scenario"] not in fam_of:
            fam_of[r["scenario"]] = r["family"]
            by_fam[r["family"]].append(r["scenario"])
    dev_ids = set()
    for fam, sids in by_fam.items():
        rng.shuffle(sids)
        n_dev = round(len(sids) * float(dev_frac))
        if len(sids) >= 3:
            n_dev = max(1, n_dev)
        dev_ids.update(sids[:n_dev])
    train = [r for r in rows if r["scenario"] not in dev_ids]
    dev = [r for r in rows if r["scenario"] in dev_ids]
    write("data/train.jsonl", train)
    write("data/dev.jsonl", dev)
    stats(train, "train")
    stats(dev, "dev")


# ---------- automatic checks ----------
def cmd_check(*paths):
    problems, seen_sc, seen_req = [], {}, defaultdict(set)
    for p in paths:
        rows = read(p)
        stats(rows, p)
        keys, ids = {}, set()
        for r in rows:
            where = f"{p}:{r.get('id')}"
            for k in ("id", "group", "request", "now", "gold", "target"):
                if k not in r:
                    problems.append(f"{where} missing '{k}'")
            if any(k not in r for k in ("id", "group", "request", "now", "gold", "target")):
                continue
            if r["id"] in ids:
                problems.append(f"{where} duplicate id")
            ids.add(r["id"])
            if r["group"] not in GROUPS:
                problems.append(f"{where} bad group {r['group']}")
            if not 2 <= len(r["request"]) <= 200 or not r["request"].isprintable():
                problems.append(f"{where} bad request text")
            try:
                datetime.fromisoformat(r["now"])
            except ValueError:
                problems.append(f"{where} bad now")
            parsed = parse(r["target"])
            if not parsed["valid"]:
                problems.append(f"{where} target is not valid output: {r['target'][:80]}")
            elif not score_item(r["gold"], parsed)["exact_ok"]:
                problems.append(f"{where} target does not match gold")
            g = r["gold"]
            if g["type"] == "act" and g["tool"] == "show_on_map" and g["args"].get("mode") not in ("place", "directions"):
                problems.append(f"{where} bad map mode")
            k = (norm_req(r["request"]), r["now"][:16])
            if k in keys and keys[k] != r["target"]:
                problems.append(f"{where} same request and time as another item but a different answer")
            elif k in keys:
                problems.append(f"{where} duplicate (same request, same time)")
            keys[k] = r["target"]
            if "scenario" in r:
                if seen_sc.setdefault(r["scenario"], p) != p:
                    problems.append(f"{where} scenario also in {seen_sc[r['scenario']]} (leak)")
            seen_req[p].add(norm_req(r["request"]))
    files = list(seen_req)
    for i in range(len(files)):
        for j in range(i + 1, len(files)):
            both = seen_req[files[i]] & seen_req[files[j]]
            if both:
                print(f"note: {len(both)} request texts appear in both {files[i]} and {files[j]} (same words, different scenario). First: {sorted(both)[:3]}")
    if problems:
        print(f"\n{len(problems)} PROBLEMS")
        for x in problems[:40]:
            print(" -", x)
        sys.exit(1)
    print("\nALL CHECKS PASSED")


# ---------- review sheet for the test candidates ----------
def human(g):
    if g["type"] == "act":
        parts = []
        for k, v in g["args"].items():
            if k == "date":
                v = f"{v} ({date.fromisoformat(v):%a})"
            parts.append(f"{k}={v}")
        return f"ACT {g['tool']} " + " ".join(parts)
    if g["type"] == "ask":
        known = " ".join(f"{k}={v}" for k, v in g["known"].items())
        return f"ASK {g['field']} ({g['tool']}) known: {known or 'nothing'}"
    return f"DECLINE {g['reason']}"


def cmd_review_export(cands, out="data/review.csv"):
    rows = read(cands)
    with open(out, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["id", "group", "now", "request", "expected_answer", "ok (y or n)", "note"])
        for r in rows:
            now = datetime.fromisoformat(r["now"])
            w.writerow([r["id"], r["group"], f"{now:%a %Y-%m-%d %H:%M}", r["request"], human(r["gold"]), "", ""])
    print(f"wrote {out} with {len(rows)} rows. Open it in Excel or Google Sheets, fill the ok column with y or n for EVERY row, save as CSV.")


def cmd_review_apply(cands, sheet, out="data/test_reviewed.jsonl"):
    by_id = {r["id"]: r for r in read(cands)}
    kept, bad, blank = [], 0, 0
    with open(sheet, newline="", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            ok = (row.get("ok (y or n)") or "").strip().lower()
            if ok not in ("y", "n"):
                blank += 1
            elif ok == "n":
                bad += 1
            else:
                r = by_id[row["id"]]
                r["request"] = row["request"].strip()
                r["reviewed"] = True
                kept.append(r)
    if blank:
        sys.exit(f"{blank} rows have no y or n yet. Review every row, then run this again.")
    write(out, kept)
    print(f"kept {len(kept)}, dropped {bad}")


# ---------- the user's own items ----------
MINE_COLS = ["id", "group", "now", "weekday", "request", "outcome", "tool", "field_or_reason",
             "title", "body", "text", "query", "mode", "seconds", "time", "date"]


def cmd_my_template(n="60", out="data/mine.csv"):
    rng = random.Random(7)
    with open(out, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(MINE_COLS)
        for i in range(int(n)):
            now = rand_now(rng)
            w.writerow([f"m{i + 1:03d}", "", now.isoformat(timespec="seconds"), f"{now:%A}", ""] + [""] * 11)
    print(f"wrote {out}")


def cmd_import_mine(sheet, out="data/mine.jsonl"):
    items, errors = [], []
    with open(sheet, newline="", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            if not (row["request"] or "").strip():
                continue
            rid = row["id"]
            try:
                items.append(row_to_item(row))
            except ValueError as e:
                errors.append(f"{rid}: {e}")
    if errors:
        sys.exit("fix these rows and run again:\n - " + "\n - ".join(errors))
    write(out, items)
    stats(items, "mine")


def row_to_item(row):
    g = row["group"].strip()
    if g not in GROUPS:
        raise ValueError(f"group must be one of {GROUPS}")
    datetime.fromisoformat(row["now"])
    out = row["outcome"].strip().lower()
    tool, fr = row["tool"].strip(), row["field_or_reason"].strip()
    given = {}
    for k in ("title", "body", "text", "query", "mode", "seconds", "time", "date"):
        v = (row.get(k) or "").strip()
        if v:
            given[k] = v
    if out == "act":
        if tool not in SPEC:
            raise ValueError("act needs a valid tool")
        args = {}
        for k, t in SPEC[tool].items():
            v = NORM[t](given.get(k, "")) if given.get(k) else None
            if v is None:
                raise ValueError(f"act {tool} needs a valid {k}")
            args[k] = given[k] if t == "text" else v
        if tool == "show_on_map" and args["mode"].lower() not in ("place", "directions"):
            raise ValueError("mode must be place or directions")
        gold = {"type": "act", "tool": tool, "args": args}
    elif out == "ask":
        if tool not in SPEC or not (fr in SPEC[tool] or (fr == "ampm" and "time" in SPEC[tool])):
            raise ValueError("ask needs a valid tool and field")
        known = {k: v for k, v in given.items() if k in SPEC[tool]}
        gold = {"type": "ask", "tool": tool, "field": fr, "known": known}
    elif out == "decline":
        if fr not in REASONS:
            raise ValueError(f"decline reason must be one of {REASONS}")
        gold = {"type": "decline", "reason": fr}
    else:
        raise ValueError("outcome must be act, ask or decline")
    call = to_call(gold)
    return {"id": row["id"], "group": g, "request": row["request"].strip(), "now": row["now"], "gold": gold,
            "call": call, "target": render(call), "origin": "mine"}


# ---------- similarity between test and training ----------
def grams(s, n=4):
    s = f" {norm_req(s)} "
    return {s[i:i + n] for i in range(max(1, len(s) - n + 1))}


THRESHOLD = 0.8


def cmd_similarity(test, *train_files):
    train = [grams(r["request"]) for p in train_files for r in read(p)]
    flagged, rows = [], read(test)
    for r in rows:
        a = grams(r["request"])
        best = max(len(a & b) / len(a | b) for b in train)
        if best >= THRESHOLD:
            flagged.append((best, r))
    flagged.sort(key=lambda x: -x[0])
    print(f"{len(flagged)} of {len(rows)} test items have a train/dev request at least {THRESHOLD} similar")
    for s, r in flagged[:25]:
        print(f"  {s:.2f}  {r['id']}  {r['request']}")
    if flagged:
        with open("data/similar_ids.txt", "w") as f:
            f.write("\n".join(r["id"] for _, r in flagged))
        print("ids saved to data/similar_ids.txt (rewrite those requests or drop them)")


# ---------- lock the test set ----------
def sha(path):
    return hashlib.sha256(open(path, "rb").read()).hexdigest()


def cmd_lock(*parts):
    out = "data/test.jsonl"
    drop = set(open("data/similar_ids.txt").read().split()) if os.path.exists("data/similar_ids.txt") else set()
    rows = [r for p in parts for r in read(p) if r["id"] not in drop]
    seen = {norm_req(r["request"]) for p in ("data/train.jsonl", "data/dev.jsonl") for r in read(p)}
    kept, dups = [], 0
    for r in rows:
        k = norm_req(r["request"])
        if k in seen:
            dups += 1
            continue
        seen.add(k)
        kept.append(r)
    write(out, kept)
    stats(kept, "TEST")
    open("data/test.sha256", "w").write(sha(out))
    print(f"dropped {len(drop)} similar and {dups} exact duplicates. Hash saved. DO NOT EDIT {out} from now on.")


def cmd_verify_lock():
    ok = sha("data/test.jsonl") == open("data/test.sha256").read().strip()
    print("test set is untouched" if ok else "TEST SET WAS CHANGED")


# ---------- predictions for the scorer dry run ----------
def cmd_oracle(gold, mode="truth", out="data/preds.jsonl"):
    rows = read(gold)
    lazy = {"always_act": '<start_function_call>call:add_note{text:<escape>x<escape>}<end_function_call>',
            "always_decline": '<start_function_call>call:decline{reason:<escape>no_tool<escape>}<end_function_call>'}
    write(out, [{"id": r["id"], "output": r["target"] if mode == "truth" else lazy[mode]} for r in rows])


def cmd_peek(path, n="30", seed="1"):
    """Print n random items in a readable way (for spot-checking)."""
    rows = read(path)
    random.Random(int(seed)).shuffle(rows)
    for r in rows[:int(n)]:
        now = datetime.fromisoformat(r["now"])
        print(f"{r['id']} [{r['group']}] now {now:%a %Y-%m-%d %H:%M}\n   \"{r['request']}\"\n   -> {human(r['gold'])}")


COMMANDS = {"peek": cmd_peek, "split": cmd_split, "check": cmd_check, "review-export": cmd_review_export,
            "review-apply": cmd_review_apply, "my-template": cmd_my_template, "import-mine": cmd_import_mine,
            "similarity": cmd_similarity, "lock": cmd_lock, "verify-lock": cmd_verify_lock, "oracle": cmd_oracle}

if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] not in COMMANDS:
        sys.exit("commands: " + ", ".join(COMMANDS))
    COMMANDS[sys.argv[1]](*sys.argv[2:])