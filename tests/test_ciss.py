import csv
import http.client
import io
import urllib.error
import urllib.request
import zipfile

import pytest

from casefile import ciss

SUMMARY = "V2 was stopped. The front of V2 contacted the back of V1."


def write_zip(path, crash=None, gv=None, vpic=None, cdc_sides=("B",)):
    key = {"CASEID": "7", "VEHNO": "1"}
    tables = {
        "CRASH.csv": [
            {"CASEID": "7", "CRASHYEAR": "2022", "CRASHMONTH": "3", "VEHICLES": "2"}
            | {"EVENTS": "1", "SUMMARY": SUMMARY}
            | (crash or {})
        ],
        "GV.csv": [key | {"DAMPLANE": "B", "MODELYR": "2015"} | (gv or {})],
        "VPICDECODE.csv": [key | {"Make": "HONDA", "Model": "Civic"} | (vpic or {})],
        "CDC.csv": [key | {"CDCPLANE": side} for side in cdc_sides],
    }
    with zipfile.ZipFile(path, "w") as z:
        for name, rows in tables.items():
            text = io.StringIO()
            writer = csv.DictWriter(text, rows[0])
            writer.writeheader()
            writer.writerows(rows)
            z.writestr(f"CISS/{name}", text.getvalue().encode("latin-1"))
    return path


def test_load_keeps_a_one_impact_two_vehicle_crash(tmp_path):
    [crash] = ciss.load(write_zip(tmp_path / "c.zip"))
    assert crash.model_dump() == {
        "caseid": "7",
        "year": 2022,
        "month": 3,
        "make": "HONDA",
        "model": "Civic",
        "model_year": "2015",
        "side": "back",
        "summary": SUMMARY,
    }


@pytest.mark.parametrize(
    "change",
    [
        {"crash": {"VEHICLES": "3"}},
        {"crash": {"EVENTS": "2"}},
        {"crash": {"SUMMARY": "V1 and V2 made contact."}},
        {"gv": {"DAMPLANE": "T"}},
        {"cdc_sides": ("B", "L")},
        {"vpic": {"Make": ""}},
    ],
    ids=["three vehicles", "two impacts", "side not in summary", "top", "two sides", "no make"],
)
def test_load_skips(tmp_path, change):
    assert ciss.load(write_zip(tmp_path / "c.zip", **change)) == []


def test_fetch_rejects_a_bad_checksum(tmp_path):
    source = tmp_path / "source"
    source.write_bytes(b"cut short")
    target = tmp_path / "data" / "c.zip"
    with pytest.raises(ValueError, match="checksum"):
        ciss.fetch(target, url=source.as_uri())
    assert not target.exists()


@pytest.mark.parametrize(
    "error", [http.client.IncompleteRead(b"half"), urllib.error.URLError("no route")]
)
def test_fetch_reports_a_broken_connection(tmp_path, monkeypatch, error):
    def urlopen(url, timeout):
        raise error

    monkeypatch.setattr(urllib.request, "urlopen", urlopen)
    with pytest.raises(ValueError, match="could not download"):
        ciss.fetch(tmp_path / "c.zip")
    assert not (tmp_path / "c.zip").exists()
