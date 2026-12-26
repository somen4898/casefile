"""A stand-in for the model that gives queued replies and remembers its prompts."""

import json

from casefile.llm import Reply

PAPERS = "Hood: $900\nTrunk lid: $700\nThe back of V1 was hit."
FIELDS = {
    "policy_number": "PN-1",
    "policy_start": "2022-01-01",
    "policy_end": "2022-12-31",
    "limit": 5000,
    "crash_date": "2022-06-01",
    "amount": 1600,
    "parts": ["Hood", "Trunk lid"],
    "prior_claims": [],
}
SIDES = {"report_side": "back", "statement_side": "back", "estimate_sides": ["front", "back"]}
HOOD = {"type": "damage_mismatch", "quote": "Hood: $900"}


def found(*findings):
    return SIDES | {"findings": list(findings)}


def answer(*findings, **fields):
    return {"fields": FIELDS | fields, **found(*findings)}


def recheck(accept, *findings):
    return {"accept": accept, **found(*findings)}


ACCEPT = SIDES | {"accept": True, "reasons": []}


def reject(code="missed_problem", note="look at the hood"):
    return SIDES | {"accept": False, "reasons": [{"code": code, "note": note}]}


class Scripted:
    def __init__(self, *replies, tokens=10):
        self.replies, self.tokens, self.prompts = list(replies), tokens, []

    def complete(self, system, prompt, schema=None):
        self.prompts.append(prompt)
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        text = reply if isinstance(reply, str) else json.dumps(reply)
        return Reply(text, self.tokens - 1, 1, 0.5)
