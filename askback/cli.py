from __future__ import annotations

import argparse
import csv
import json
import os
import sys
import webbrowser

from .core import Tally, extract, load_fields, matches, reply, same, tally
from .model import chat


def show(findings) -> str:
    out = []
    for x in findings:
        if x.status == "found":
            out.append(f"  {x.field}: {x.value}   (\"{' '.join(x.quote.split())}\")")
        elif x.status == "missing":
            out.append(f"  {x.field}: not stated")
        else:
            out.append(f"  {x.field}: refused \"{x.value}\", {x.reason}")
    return "\n".join(out)


def evaluate(ask, fields, path: str, repeat: int, out: str | None) -> str:
    total, rows, cases = Tally(), [], 0
    with open(path, encoding="utf-8") as f:
        for n, line in enumerate(f, 1):
            if not line.strip():
                continue
            try:
                case = json.loads(line)
                message, truth = case["message"], case["truth"]
                strange = set(truth) - {x.name for x in fields}
            except (json.JSONDecodeError, KeyError, TypeError):
                raise ValueError(f"{path}, line {n}: needs 'message' and 'truth'") from None
            if strange:
                raise ValueError(f"{path}, line {n}: unknown fields {', '.join(sorted(strange))}")
            runs = [extract(ask, message, fields) for _ in range(repeat)]
            cases += 1
            tally(runs[0], truth, total)
            for i, first in enumerate(runs[0]):
                answers = [r[i].value if r[i].status == "found" else "" for r in runs]
                mine = answers[0]
                accepted = truth.get(first.field)
                right = any(matches(mine, a) for a in accepted) if accepted else not mine
                agree = sum(same(mine, a) for a in answers) / repeat
                rows.append([f"{agree:.2f}", "yes" if right else "no", first.field])
    if not cases:
        raise ValueError("there are no cases to test")
    if out:
        with open(out, "w", newline="", encoding="utf-8") as f:
            csv.writer(f).writerows([["confidence", "correct", "field"], *rows])
    stated, silent = total.right + total.wrong + total.missed, total.invented + total.quiet
    return (f"{cases} messages, {stated + silent} facts checked\n"
            f"  Stated by the customer: {stated}. Right {total.right}, wrong {total.wrong}, missed {total.missed}\n"
            f"  Not stated: {silent}. Correctly left open {total.quiet}, invented {total.invented}")


def main(argv: list[str] | None = None) -> int:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--fields", required=True, help="JSON list of the facts you need")
    common.add_argument("--model", help="name of the model to ask")
    common.add_argument("--base-url", default=os.environ.get("ASKBACK_BASE_URL", "http://localhost:11434/v1"))
    common.add_argument("--saved", metavar="FILE", help="use a saved model reply and ask no model")
    p = argparse.ArgumentParser(prog="askback", description="Checked facts from messy messages, and a reply that asks for the rest.")
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("read", parents=[common], help="read one message")
    r.add_argument("message", help="text file, or - to paste it")
    w = sub.add_parser("app", parents=[common], help="open the approval page in your browser")
    w.add_argument("--port", type=int, default=8765)
    w.add_argument("--out", default="approved.jsonl")
    w.add_argument("--no-browser", action="store_true")
    e = sub.add_parser("eval", parents=[common], help="measure mistakes on messages with known answers")
    e.add_argument("cases", help="one JSON case per line")
    e.add_argument("--repeat", type=int, default=1, help="ask this many times; agreement becomes the confidence")
    e.add_argument("--replies", metavar="FILE", help="score saved replies, one JSON object with 'text' per line, and ask no model")
    e.add_argument("--out", help="save a CSV that letitrun can read")
    a = p.parse_args(argv)
    try:
        fields = load_fields(a.fields)
        if getattr(a, "replies", None):
            if a.repeat != 1:
                raise ValueError("--replies holds one reply per message, so leave out --repeat")
            with open(a.replies, encoding="utf-8") as f:
                texts = [json.loads(line)["text"] for line in f if line.strip()]
            with open(a.cases, encoding="utf-8") as f:
                if len(texts) != sum(bool(line.strip()) for line in f):
                    raise ValueError("there must be exactly one saved reply per message")
            queue = iter(texts)
            ask = lambda _: next(queue)
        elif a.saved:
            with open(a.saved, encoding="utf-8") as f:
                text = f.read()
            ask = lambda _: text
        elif a.model:
            ask = chat(a.base_url, a.model, os.environ.get("ASKBACK_API_KEY", ""))
        else:
            raise ValueError("name a model with --model, or a saved reply with --saved")
        if a.cmd == "read":
            if a.message == "-":
                message = sys.stdin.read()
            else:
                with open(a.message, encoding="utf-8") as f:
                    message = f.read()
            found = extract(ask, message, fields)
            print("What the customer said\n" + show(found) + "\n\nDraft reply\n\n" + reply(found, fields))
        elif a.cmd == "eval":
            if a.repeat < 1:
                raise ValueError("--repeat must be at least 1")
            print(evaluate(ask, fields, a.cases, a.repeat, a.out))
        else:
            from .web import make_server
            server = make_server(ask, fields, a.out, a.port)
            url = f"http://127.0.0.1:{server.server_address[1]}"
            print(f"askback is open at {url}\nPress Ctrl+C here to stop.", flush=True)
            if not a.no_browser:
                webbrowser.open(url)
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                print()
            finally:
                server.server_close()
    except (OSError, ValueError, KeyError, TypeError) as err:
        print(f"askback: {err}", file=sys.stderr)
        return 2
    return 0
