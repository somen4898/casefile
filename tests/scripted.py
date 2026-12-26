"""A stand-in for the model that gives queued replies and remembers its prompts."""

import json

from casefile.llm import Reply

PAPERS = "Hood: $900\nTrunk lid: $700\nThey hit the back of my car.\nThe back of V1 was hit."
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


def reading(hood="back", statement="back", quote="Hood: $900"):
    """What an agent reads off PAPERS. The hood on another side is a damage_mismatch."""
    return {
        "report": {"quote": "The back of V1 was hit.", "side": "back"},
        "statement": {"quote": "They hit the back of my car.", "side": statement},
        "estimate": [
            {"quote": quote, "side": hood},
            {"quote": "Trunk lid: $700", "side": "back"},
        ],
    }


CLEAN = reading()
DAMAGE = reading(hood="front")


def answer(read=CLEAN, **fields):
    return {"fields": FIELDS | fields, **read}


def recheck(accept, read=CLEAN):
    return {"accept": accept, **read}


ACCEPT = {"accept": True, "reasons": []}


def reject(code="misread_estimate", note="look at the hood"):
    return {"accept": False, "reasons": [{"code": code, "note": note}]}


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
