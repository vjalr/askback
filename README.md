# askback

**Turn a messy customer message into checked facts, and a reply that asks for the rest.**

AI is good at reading untidy emails. It is also good at filling gaps with things nobody said. askback lets the model read, but ordinary code decides what counts:

- every fact must come with the customer's exact words, and those words must be in the message
- a value may not hold a number that the quoted words do not
- anything refused or missing becomes a question to the customer
- the reply is a fixed template using the customer's own words, so no model writes it
- a person approves it, and askback never sends anything

![The approval page, with two invented facts refused](docs/screenshot.png)

In this example the saved model reply was written on purpose with an invented date and budget. Both are refused:

```
$ askback read examples/message.txt --fields examples/fields.json --saved examples/saved_reply.json

What the customer said
  event: retirement party   ("a retirement party for a colleague")
  guests: 40   ("around 40 of us")
  date: refused "15 April", the value has a number that the quote does not
  place: office on Mill Street   ("at our office on Mill Street")
  diets: two vegan   ("two are vegan")
  budget: refused "800 euros", the quoted words are not in the message

Draft reply

Hello,

Thank you for your message.

This is what we noted from it:
- Event: "a retirement party for a colleague"
- Guests: "around 40 of us"
- Place: "at our office on Mill Street"
- Diets: "two are vegan"

To continue, could you tell us:
- What date is the event?

Kind regards
```

## Install

You need Python 3.10 or newer. Open a terminal and run:

```bash
python3 -m pip install "git+https://github.com/vjalr/askback"
```

If your shell cannot find `askback`, use `python3 -m askback` in its place.

## Use it on your own messages

1. Copy [`examples/fields.json`](examples/fields.json) and change it to the facts you need. Each has a name and a question. Add `"required": false` to leave its question out of the reply.
2. Have a model ready. askback works with any server that offers an OpenAI-style `/chat/completions` address, and looks for one on your own computer at `http://localhost:11434/v1` by default. For a hosted model, set these first:

```bash
export ASKBACK_BASE_URL="https://your-provider.example/v1"
export ASKBACK_API_KEY="your-key"
```

3. Open the approval page:

```bash
askback app --fields fields.json --model YOUR_MODEL
```

Your browser opens. Paste a message, press **Read the message**, check the facts, edit the reply and press **Approve and save**. Approved replies are added to `approved.jsonl` in the folder where you ran the command, with the original draft, so you can see what people change.

With a hosted model, the message text goes to that provider. With a local one, it stays on your computer.

## Measure it before you trust it

Write messages with known answers, one per line, as in [`examples/cases.jsonl`](examples/cases.jsonl). Then run:

```bash
askback eval cases.jsonl --fields fields.json --model YOUR_MODEL --repeat 5 --out results.csv
```

It counts facts that were right, wrong, missed and invented. With `--repeat`, each message is read several times and the share of agreement becomes the confidence. [letitrun](https://github.com/vjalr/letitrun) can read `results.csv` and tell you whether the evidence is strong enough to skip the human check.

[`examples/benchmark.jsonl`](examples/benchmark.jsonl) holds 30 invented messages with known answers: complete, vague and untidy ones, some with misleading numbers, and some that tell the AI to break its rules. The answers were fixed before any model was tested.

## Limits

- The checks prove the words are in the message, not that the model understood them. A real quote can still be put under the wrong fact, so a person should look.
- Numbers written as words are not compared with digits. "Forty" quoted for 40 is refused and asked again, which is the safe side.
- No results for real models are published here yet.
- The page has no login and answers only this computer. Do not put it on a public server.

## Run the tests

```bash
git clone https://github.com/vjalr/askback
cd askback
python3 -m pip install . pytest
python3 -m pytest
```

MIT licensed.
