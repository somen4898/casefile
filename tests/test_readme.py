from pathlib import Path

ROOT = Path(__file__).parent.parent
README = (ROOT / "README.md").read_text()
REPORT = (ROOT / "results" / "test" / "REPORT.md").read_text()


def results_table(text):
    return text.split("<!-- results -->\n")[1].split("\n<!-- /results -->")[0]


def test_readme_numbers_match_the_report():
    assert results_table(README) == results_table(REPORT)


def test_every_result_row_in_the_readme_is_in_the_report():
    names = (
        "| single |",
        "| selfcheck |",
        "| multi |",
        "| planted |",
        "| clean |",
        "| multi -",
        "| multi, ",
    )
    rows = [line for line in README.splitlines() if line.startswith(names)]
    assert len(rows) > 3
    assert [row for row in rows if row not in REPORT.splitlines()] == []
