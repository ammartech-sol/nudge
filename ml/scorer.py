import json, re, sys
from collections import defaultdict
from datetime import date
from contract import SPEC, REASONS

CALL_RE = re.compile(r"<start_function_call>\s*call:(\w+)\{(.*?)\}\s*<end_function_call>", re.S)
ARG_RE = re.compile(r"(\w+):(?:<escape>(.*?)<escape>|([^,}]*))", re.S)


def norm_time(v):
    m = re.fullmatch(r"(\d{1,2}):(\d{2})(?::\d{2})?", v.strip())
    if not m or int(m[1]) > 23 or int(m[2]) > 59:
        return None
    return f"{int(m[1]):02d}:{m[2]}"


def norm_date(v):
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", v.strip()):
        return None
    try:
        return date.fromisoformat(v.strip()).isoformat()
    except ValueError:
        return None


def norm_int(v):
    try:
        n = int(float(v))
        return n if n > 0 else None
    except ValueError:
        return None


def norm_text(v):
    t = re.sub(r"\s+", " ", v).strip().strip(".!?,;:").casefold()
    return t or None


NORM = {"time": norm_time, "date": norm_date, "int": norm_int, "text": norm_text}


def parse(output):
    calls = CALL_RE.findall(output or "")
    if len(calls) != 1:
        return {"kind": "invalid", "valid": False}
    name, body = calls[0]
    args = {}
    for k, esc, plain in ARG_RE.findall(body):
        args[k] = esc if esc else plain.strip()
    if name == "ask":
        tool, field = args.pop("tool", None), args.pop("field", None)
        ok = (tool in SPEC and field is not None
              and (field in SPEC[tool] or (field == "ampm" and "time" in SPEC[tool]))
              and set(args) <= set(SPEC[tool]))
        return {"kind": "ask", "tool": tool, "field": field, "valid": ok}
    if name == "decline":
        reason = args.get("reason")
        return {"kind": "decline", "reason": reason, "valid": reason in REASONS and set(args) == {"reason"}}
    if name in SPEC:
        norm = {k: (NORM[t](args[k]) if k in args else None) for k, t in SPEC[name].items()}
        ok = set(args) == set(SPEC[name]) and all(v is not None for v in norm.values())
        return {"kind": "act", "tool": name, "args": norm, "valid": ok}
    return {"kind": "invalid", "valid": False}


def args_match(pred_args, gold_args, spec):
    for k, t in spec.items():
        g = gold_args.get(k)
        options = g if isinstance(g, list) else [g]
        if pred_args.get(k) not in {NORM[t](str(o)) for o in options}:
            return False
    return True


def score_item(gold, pred):
    g, k = gold["type"], pred["kind"]
    r = {"gold": g, "pred": k, "valid": pred["valid"], "decision_ok": g == k,
         "false_action": g in ("ask", "decline") and k == "act",
         "missed_action": g == "act" and k in ("ask", "decline")}
    if g == "act":
        r["exact_ok"] = (k == "act" and pred["tool"] == gold["tool"]
                         and args_match(pred["args"], gold["args"], SPEC[gold["tool"]]))
        r["wrong_action"] = k == "act" and not r["exact_ok"]
    elif g == "ask":
        r["exact_ok"] = k == "ask" and pred["tool"] == gold["tool"] and pred["field"] == gold["field"]
        r["wrong_action"] = False
    else:
        r["exact_ok"] = k == "decline"
        r["wrong_action"] = False
    return r


def pct(rows, key, cond=lambda r: True):
    sub = [r for r in rows if cond(r)]
    return f"{100 * sum(r[key] for r in sub) / len(sub):5.1f}%" if sub else "  n/a "


def report(name, rows):
    print(f"{name:<18} n={len(rows):<4} valid {pct(rows,'valid')} | decision {pct(rows,'decision_ok')} | exact {pct(rows,'exact_ok')} | "
          f"FALSE-ACTION {pct(rows,'false_action', lambda r: r['gold']!='act')} | "
          f"missed {pct(rows,'missed_action', lambda r: r['gold']=='act')} | "
          f"wrong-args {pct(rows,'wrong_action', lambda r: r['gold']=='act')}")


def main(gold_path, pred_path, out_path=None):
    gold = {j["id"]: j for j in map(json.loads, open(gold_path, encoding="utf-8")) if j}
    preds = {j["id"]: j["output"] for j in map(json.loads, open(pred_path, encoding="utf-8")) if j}
    missing = set(gold) - set(preds)
    if missing:
        sys.exit(f"{len(missing)} gold items have no prediction, e.g. {sorted(missing)[:3]}")
    rows, by_group = [], defaultdict(list)
    for i, item in gold.items():
        r = score_item(item["gold"], parse(preds[i]))
        r.update(id=i, group=item.get("group", "all"))
        rows.append(r)
        by_group[r["group"]].append(r)
    report("ALL", rows)
    for grp, rs in sorted(by_group.items()):
        report(grp, rs)
    if out_path:
        with open(out_path, "w", encoding="utf-8") as f:
            for r in rows:
                f.write(json.dumps(r) + "\n")


if __name__ == "__main__":
    main(*sys.argv[1:4])