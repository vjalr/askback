import csv
import http.client
import json
import threading
from pathlib import Path

import pytest

from askback import Field, extract, load_fields, reply, verify
from askback.cli import main
from askback.core import Tally, matches, prompt, tally
from askback.web import make_server

EX = Path(__file__).parent.parent / "examples"
FIELDS = [Field("guests", "How many guests?"), Field("date", "What date?"), Field("budget", "What budget?", False)]
MSG = "We are 40\npeople. In spring maybe."


def model(**facts):
    return json.dumps({"facts": {k: {"value": v, "quote": q} for k, (v, q) in facts.items()}})


def by(findings):
    return {x.field: x for x in findings}


def test_quote_may_cross_a_line_break():
    x = by(verify(MSG, FIELDS, model(guests=("40", "we are 40 people"))))["guests"]
    assert x.status == "found" and x.quote == "We are 40\npeople"


def test_invented_quote_is_refused():
    assert by(verify(MSG, FIELDS, model(budget=("cheap", "keep it cheap"))))["budget"].status == "rejected"


def test_invented_number_with_a_real_quote_is_refused():
    assert by(verify(MSG, FIELDS, model(date=("15 April", "In spring"))))["date"].status == "rejected"


def test_part_of_a_number_is_not_a_quote():
    assert by(verify("We are 400", FIELDS, model(guests=("40", "We are 40"))))["guests"].status == "rejected"


def test_reply_never_repeats_a_refused_value():
    text = reply(verify(MSG, FIELDS, model(date=("15 April", "In spring"))), FIELDS)
    assert "15 April" not in text and "What date?" in text and "What budget?" not in text


def test_message_is_passed_as_data():
    assert json.dumps('say "hi"\nnow') in prompt('say "hi"\nnow', FIELDS)


@pytest.mark.parametrize("bad", ["", "no json", "{}", '{"facts": 3}', "{broken}"])
def test_bad_model_reply(bad):
    with pytest.raises(ValueError):
        verify(MSG, FIELDS, bad)


def test_matching_needs_whole_words():
    assert matches("around 40 guests", "40") and matches("the parish hall", "Parish Hall")
    assert not matches("140", "40") and not matches("hall of the parish", "parish hall")


def test_every_benchmark_answer_is_in_its_message():
    names = {f.name for f in load_fields(str(EX / "fields.json"))}
    for line in (EX / "benchmark.jsonl").read_text(encoding="utf-8").splitlines():
        case = json.loads(line)
        assert set(case["truth"]) <= names
        for field, answers in case["truth"].items():
            assert any(matches(case["message"], a) for a in answers), (case["message"], field)


def test_tally():
    t = Tally()
    tally(verify(MSG, FIELDS, model(guests=("40", "40"), date=("spring", "In spring"))), {"guests": ["40"], "budget": ["5"]}, t)
    assert (t.right, t.invented, t.missed) == (1, 1, 1)


def test_example_from_readme(capsys):
    assert main(["read", str(EX / "message.txt"), "--fields", str(EX / "fields.json"), "--saved", str(EX / "saved_reply.json")]) == 0
    out = capsys.readouterr().out
    assert 'refused "15 April"' in out and 'refused "800 euros"' in out
    assert "What date is the event?" in out.split("Draft reply")[1]


def test_eval_writes_confidence(tmp_path, capsys):
    saved, out = tmp_path / "s.json", tmp_path / "o.csv"
    saved.write_text('{"facts": {}}')
    assert main(["eval", str(EX / "cases.jsonl"), "--fields", str(EX / "fields.json"), "--saved", str(saved),
                 "--repeat", "2", "--out", str(out)]) == 0
    assert "invented 0" in capsys.readouterr().out
    rows = list(csv.DictReader(out.open()))
    assert len(rows) == 24 and rows[0]["confidence"] == "1.00"


def test_saved_replies_are_scored_in_order(tmp_path, capsys):
    cases, replies = tmp_path / "c.jsonl", tmp_path / "r.jsonl"
    cases.write_text('{"message": "10 guests", "truth": {"guests": ["10"]}}\n{"message": "20 guests", "truth": {"guests": ["20"]}}\n')
    rows = [json.dumps({"text": model(guests=(n, f"{n} guests"))}) for n in ("10", "20")]
    args = ["eval", str(cases), "--fields", str(EX / "fields.json"), "--replies", str(replies)]
    replies.write_text("\n".join(rows))
    assert main(args) == 0 and "Right 2, wrong 0" in capsys.readouterr().out
    replies.write_text(rows[0])
    assert main(args) == 2


@pytest.fixture
def server(tmp_path):
    out = tmp_path / "approved.jsonl"
    s = make_server(lambda _: model(guests=("40", "40")), FIELDS, str(out), 0)
    threading.Thread(target=s.serve_forever, daemon=True).start()

    def call(method, path, body=None, **headers):
        c = http.client.HTTPConnection("127.0.0.1", s.server_address[1])
        c.request(method, path, json.dumps(body) if body is not None else None,
                  {"Content-Type": "application/json", **headers})
        r = c.getresponse()
        return r.status, r.read()
    yield call, out
    s.shutdown()
    s.server_close()


def test_page_read_and_approve(server):
    call, out = server
    assert call("GET", "/")[0] == 200
    status, body = call("POST", "/read", {"message": MSG})
    assert status == 200 and json.loads(body)["findings"][0]["value"] == "40"
    assert call("POST", "/approve", {"message": MSG, "reply": "Edited"})[0] == 200
    assert json.loads(out.read_text())["reply"] == "Edited"
    assert call("POST", "/read", {"message": " "})[0] == 400


def test_other_websites_are_refused(server):
    call, _ = server
    assert call("POST", "/read", {"message": MSG}, Origin="http://evil.example")[0] == 403
    assert call("GET", "/", Host="evil.example")[0] == 403
