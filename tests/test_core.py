import json
from datetime import datetime

import pytest

from cadence.cli import main
from cadence.core import (
    CronError,
    explain,
    lint,
    matches,
    next_runs,
    parse,
    render_json,
)


def test_parse_basic():
    s = parse("0 9 * * 1-5")
    assert s.minute.values == frozenset({0})
    assert s.hour.values == frozenset({9})
    assert s.dow.values == frozenset({1, 2, 3, 4, 5})


def test_parse_step():
    s = parse("*/15 * * * *")
    assert s.minute.values == frozenset({0, 15, 30, 45})


def test_parse_list_and_names():
    s = parse("0 0 * JAN,MAR MON,FRI")
    assert s.month.values == frozenset({1, 3})
    assert s.dow.values == frozenset({1, 5})


def test_parse_range_with_names():
    s = parse("0 0 * JAN-DEC MON-FRI")
    assert len(s.month.values) == 12
    assert s.dow.values == frozenset({1, 2, 3, 4, 5})


def test_sunday_seven_normalizes_to_zero():
    assert parse("0 0 * * 7").dow.values == frozenset({0})


def test_macro_expansion():
    assert parse("@daily").hour.values == frozenset({0})
    assert parse("@hourly").minute.values == frozenset({0})


@pytest.mark.parametrize("expr", [
    "0 9 * *",          # too few fields
    "60 9 * * *",       # minute out of range
    "*/0 * * * *",      # zero step
    "0 9 * * FOO",      # unknown name
    "0 9 * * 5-2",      # descending range
])
def test_invalid_expressions_raise(expr):
    with pytest.raises(CronError):
        parse(expr)


def test_explain_contains_readable_words():
    text = explain(parse("30 9 * * MON-FRI"))
    assert "minute 30" in text
    assert "MON" in text or "FRI" in text


def test_lint_flags_dom_and_dow():
    issues = lint(parse("0 0 1 * MON"))
    assert any(i.code == "DOM_AND_DOW_RESTRICTED" for i in issues)


def test_lint_clean_for_normal_expr():
    assert lint(parse("0 9 * * 1-5")) == []


def test_matches_weekday():
    s = parse("0 9 * * 1-5")
    assert matches(s, datetime(2026, 12, 16, 9, 0))  # Wednesday
    assert not matches(s, datetime(2026, 12, 19, 9, 0))  # Saturday
    assert not matches(s, datetime(2026, 12, 16, 10, 0))


def test_next_runs_ordering_and_count():
    s = parse("0 9 * * *")
    runs = next_runs(s, after=datetime(2026, 12, 15, 10, 0), count=3)
    assert len(runs) == 3
    assert runs == sorted(runs)
    assert all(r.hour == 9 and r.minute == 0 for r in runs)
    assert runs[0] == datetime(2026, 12, 16, 9, 0)


def test_json_report_shape():
    data = json.loads(render_json(parse("*/5 * * * *")))
    assert data["expression"] == "*/5 * * * *"
    assert data["fields"]["minute"] == [0, 5, 10, 15, 20, 25, 30, 35, 40, 45, 50, 55]
    assert "explanation" in data


def test_cli_valid_and_invalid(tmp_path):
    assert main(["check", "0 9 * * 1-5", "--no-next"]) == 0
    assert main(["check", "bad expression", "--no-next"]) == 2


def test_cli_fail_on_warning():
    assert main(["check", "0 0 1 * MON", "--no-next", "--fail-on-warning"]) == 1
    assert main(["check", "0 9 * * 1-5", "--no-next", "--fail-on-warning"]) == 0



def test_every_macro_expands():
    s = parse("@every 15m")
    assert s.minute.values == frozenset({0, 15, 30, 45})
    assert s.hour.wildcard


def test_every_macro_hours_and_days():
    assert parse("@every 6h").hour.values == frozenset({0, 6, 12, 18})
    assert parse("@every 2d").dom.values == frozenset({1, 3, 5, 7, 9, 11, 13, 15, 17, 19, 21, 23, 25, 27, 29, 31})


def test_every_macro_rejects_uneven():
    with pytest.raises(CronError):
        parse("@every 7m")   # 7 does not divide 60
    with pytest.raises(CronError):
        parse("@every 0m")
    with pytest.raises(CronError):
        parse("@every 5s")   # seconds unsupported in 5-field cron


def test_cli_every_macro():
    assert main(["check", "@every 30m", "--no-next"]) == 0
