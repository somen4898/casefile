"""Real crashes from NHTSA's Crash Investigation Sampling System (CISS), 2022."""

import csv
import hashlib
import http.client
import io
import re
import urllib.request
import zipfile
from pathlib import Path

from casefile.models import Crash

URL = "https://static.nhtsa.gov/nhtsa/downloads/CISS/2022/CISS_2022_CSV_files.zip"
SHA256 = "d4d1a33988aff255790d20ad96b996cff93d5afa9dabfd742b8b4769d29c1173"

SIDES = {"F": "front", "B": "back", "L": "left", "R": "right"}
SIDE_WORDS = {"front": r"\bfront", "back": r"\b(back|rear)", "left": r"\bleft", "right": r"\bright"}


def fetch(path: Path, url: str = URL, sha256: str = SHA256) -> None:
    try:
        with urllib.request.urlopen(url, timeout=60) as response:
            content = response.read()
    except (OSError, http.client.HTTPException) as error:
        raise ValueError(f"could not download {url}: {error}") from error
    if hashlib.sha256(content).hexdigest() != sha256:
        raise ValueError(f"checksum mismatch for {url}: the file was cut short or has changed")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)


def load(path: Path) -> list[Crash]:
    """Crashes where two vehicles met once and the insured car was hit on one side only."""
    with zipfile.ZipFile(path) as z:
        cars = {r["CASEID"]: r for r in _rows(z, "GV.csv") if r["VEHNO"] == "1"}
        names = {r["CASEID"]: r for r in _rows(z, "VPICDECODE.csv") if r["VEHNO"] == "1"}
        hits: dict[str, set[str]] = {}
        for r in _rows(z, "CDC.csv"):
            if r["VEHNO"] == "1":
                hits.setdefault(r["CASEID"], set()).add(r["CDCPLANE"])
        crashes = []
        for r in _rows(z, "CRASH.csv"):
            caseid = r["CASEID"]
            if r["VEHICLES"] != "2" or r["EVENTS"] != "1":
                continue
            if caseid not in cars or caseid not in names:
                continue
            car, name = cars[caseid], names[caseid]
            side = SIDES.get(car["DAMPLANE"])
            if not side or hits.get(caseid, set()) - {car["DAMPLANE"]}:
                continue
            if not name["Make"] or not name["Model"]:
                continue
            if not re.search(SIDE_WORDS[side], r["SUMMARY"], re.IGNORECASE):
                continue
            crashes.append(
                Crash(
                    caseid=caseid,
                    year=r["CRASHYEAR"],
                    month=r["CRASHMONTH"],
                    make=name["Make"],
                    model=name["Model"],
                    model_year=car["MODELYR"],
                    side=side,
                    summary=r["SUMMARY"].strip(),
                )
            )
    return sorted(crashes, key=lambda c: c.caseid)


def _rows(z: zipfile.ZipFile, name: str) -> list[dict[str, str]]:
    member = next(m for m in z.namelist() if m.split("/")[-1] == name)
    return list(csv.DictReader(io.StringIO(z.read(member).decode("latin-1"))))
