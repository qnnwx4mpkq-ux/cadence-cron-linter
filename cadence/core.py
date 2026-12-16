"""Cron expression parser, linter, and plain-English explainer.

Zero third-party dependencies. Supports standard 5-field expressions and
the common @yearly/@monthly/@weekly/@daily/@hourly macros.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Set, Tuple

SEVERITY_ERROR = "error"
SEVERITY_WARNING = "warning"


class CronError(ValueError):
    """Raised when a cron expression is syntactically invalid."""


@dataclass(frozen=True)
class Field:
    name: str
    values: frozenset
    wildcard: bool
    lo: int
    hi: int


@dataclass(frozen=True)
class Schedule:
    expression: str
    minute: Field
    hour: Field
    dom: Field
    month: Field
    dow: Field

    def fields(self) -> Tuple[Field, Field, Field, Field, Field]:
        return self.minute, self.hour, self.dom, self.month, self.dow


_MACROS: Dict[str, str] = {
    "@yearly": "0 0 1 1 *",
    "@annually": "0 0 1 1 *",
    "@monthly": "0 0 1 * *",
    "@weekly": "0 0 * * 0",
    "@daily": "0 0 * * *",
    "@midnight": "0 0 * * *",
    "@hourly": "0 * * * *",
}

_MONTHS = {
    "JAN": 1, "FEB": 2, "MAR": 3, "APR": 4, "MAY": 5, "JUN": 6,
    "JUL": 7, "AUG": 8, "SEP": 9, "OCT": 10, "NOV": 11, "DEC": 12,
}
_DAYS = {
    "SUN": 0, "MON": 1, "TUE": 2, "WED": 3, "THU": 4, "FRI": 5, "SAT": 6,
}

_FIELD_SPECS = [
    ("minute", 0, 59, None),
    ("hour", 0, 23, None),
    ("day-of-month", 1, 31, None),
    ("month", 1, 12, _MONTHS),
    ("day-of-week", 0, 7, _DAYS),
]

_STEP_RE = re.compile(r"^(.+?)/(\d+)$")
_RANGE_RE = re.compile(r"^(\w+)-(\w+)$")


def _to_int(token: str, names: Optional[Dict[str, int]], lo: int, hi: int) -> int:
    token = token.strip().upper()
    if names and token in names:
        value = names[token]
    else:
        if not re.fullmatch(r"\d+", token):
            raise CronError(f"invalid token: {token!r}")
        value = int(token)
    if value < lo or value > hi:
        raise CronError(f"value {value} out of range {lo}-{hi}")
    return value


def _parse_field(raw: str, spec: Tuple[str, int, int, Optional[Dict[str, int]]]) -> Field:
    name, lo, hi, names = spec
    raw = raw.strip()
    if not raw:
        raise CronError(f"empty {name} field")
    values: Set[int] = set()
    wildcard = raw == "*"

    for part in raw.split(","):
        part = part.strip()
        if not part:
            raise CronError(f"empty element in {name} field")
        step = 1
        m = _STEP_RE.match(part)
        if m:
            part, step_raw = m.group(1), m.group(2)
            step = int(step_raw)
            if step <= 0:
                raise CronError(f"step must be positive in {name} field: {step}")

        if part == "*":
            start, end = lo, hi
        else:
            rm = _RANGE_RE.match(part)
            if rm:
                start = _to_int(rm.group(1), names, lo, hi)
                end = _to_int(rm.group(2), names, lo, hi)
                if start > end:
                    raise CronError(f"descending range in {name} field: {part}")
            else:
                start = end = _to_int(part, names, lo, hi)
        values.update(range(start, end + 1, step))

    # 7 == Sunday in day-of-week; normalize onto 0.
    if name == "day-of-week" and 7 in values:
        values.discard(7)
        values.add(0)
    return Field(name, frozenset(values), wildcard, lo, hi)


_EVERY_RE = re.compile(r"^@every\s+(\d+)(s|m|h|d)$", re.I)


def _expand_every(expression: str) -> str:
    """Expand an ``@every <n><unit>`` interval macro to a 5-field cron.

    Supported units: m (minutes), h (hours), d (days). Seconds (s) and
    intervals that do not divide a day evenly are rejected because standard
    5-field cron cannot express them faithfully.
    """
    m = _EVERY_RE.match(expression.strip())
    if not m:
        return expression
    n, unit = int(m.group(1)), m.group(2).lower()
    if n <= 0:
        raise CronError("@every interval must be positive")
    if unit == "m":
        if n > 60 or 60 % n != 0:
            raise CronError("@every minutes must evenly divide 60")
        return f"*/{n} * * * *"
    if unit == "h":
        if n > 24 or 24 % n != 0:
            raise CronError("@every hours must evenly divide 24")
        return f"0 */{n} * * *"
    if unit == "d":
        if n > 31:
            raise CronError("@every days interval out of range")
        return f"0 0 */{n} * *"
    raise CronError(f"unsupported @every unit: {unit!r} (use m, h or d)")


def parse(expression: str) -> Schedule:
    """Parse a 5-field cron expression (or a macro) into a Schedule."""
    if not isinstance(expression, str) or not expression.strip():
        raise CronError("empty expression")
    expr = expression.strip()
    if expr.lower() in _MACROS:
        expr = _MACROS[expr.lower()]
    elif expr.lower().startswith("@every"):
        expr = _expand_every(expr)
    parts = expr.split()
    if len(parts) != 5:
        raise CronError(f"expected 5 fields, got {len(parts)}: {expression!r}")
    fields = [_parse_field(part, spec) for part, spec in zip(parts, _FIELD_SPECS)]
    return Schedule(expression.strip(), *fields)  # type: ignore[arg-type]


@dataclass(frozen=True)
class LintIssue:
    code: str
    severity: str
    message: str


def lint(schedule: Schedule) -> List[LintIssue]:
    """Flag ambiguous or commonly-mistaken schedule shapes."""
    issues: List[LintIssue] = []
    if not schedule.dom.wildcard and not schedule.dow.wildcard:
        issues.append(LintIssue(
            "DOM_AND_DOW_RESTRICTED",
            SEVERITY_WARNING,
            "Both day-of-month and day-of-week are restricted; many cron "
            "implementations combine them with OR, so the job may run on more "
            "days than expected.",
        ))
    if schedule.minute.wildcard and schedule.hour.wildcard:
        issues.append(LintIssue(
            "VERY_FREQUENT",
            SEVERITY_WARNING,
            "Schedule runs every minute; confirm this is intentional.",
        ))
    return issues


def explain(schedule: Schedule) -> str:
    """Render a schedule as a plain-English sentence."""
    mi, hr, dm, mo, dw = schedule.fields()

    def fmt(field: Field, names: Optional[Dict[str, int]] = None) -> str:
        vals = sorted(field.values)
        if field.wildcard:
            return "every " + field.name
        if names:
            rev = {v: k for k, v in names.items()}
            return ", ".join(rev.get(v, str(v)) for v in vals)
        return ", ".join(str(v) for v in vals)

    parts = [
        f"at minute {fmt(mi)}",
        f"of hour {fmt(hr)}",
        f"on day-of-month {fmt(dm)}",
        f"in month {fmt(mo, _MONTHS)}",
        f"on day-of-week {fmt(dw, _DAYS)}",
    ]
    return "Runs " + ", ".join(parts) + "."


def matches(schedule: Schedule, when: datetime) -> bool:
    """True if *when* is a firing time for *schedule* (cron DOM/DOW OR rule)."""
    cron_dow = (when.weekday() + 1) % 7  # Python Mon=0 -> cron Sun=0
    dom_ok = when.day in schedule.dom.values
    dow_ok = cron_dow in schedule.dow.values
    if schedule.dom.wildcard or schedule.dow.wildcard:
        day_ok = dom_ok and dow_ok
    else:
        day_ok = dom_ok or dow_ok  # Vixie cron semantics
    return (
        when.minute in schedule.minute.values
        and when.hour in schedule.hour.values
        and when.month in schedule.month.values
        and day_ok
    )


def next_runs(
    schedule: Schedule,
    after: Optional[datetime] = None,
    count: int = 3,
    horizon_days: int = 400,
) -> List[datetime]:
    """Compute the next *count* firing times by minute-granularity scan."""
    if count <= 0:
        return []
    current = (after or datetime.now()).replace(second=0, microsecond=0) + timedelta(minutes=1)
    deadline = current + timedelta(days=horizon_days)
    results: List[datetime] = []
    while current <= deadline and len(results) < count:
        if matches(schedule, current):
            results.append(current)
        current += timedelta(minutes=1)
    return results


def render_text(schedule: Schedule, with_next: bool = True) -> str:
    lines = [
        "Cadence Cron Analysis",
        "=" * 48,
        f"Expression : {schedule.expression}",
        f"Explanation: {explain(schedule)}",
    ]
    issues = lint(schedule)
    if issues:
        lines.append("")
        lines.append(f"Lint: {len(issues)} issue(s)")
        for i in issues:
            lines.append(f"  [{i.severity.upper():7}] {i.code}: {i.message}")
    else:
        lines.append("Lint: clean")
    if with_next:
        runs = next_runs(schedule, count=3)
        lines.append("")
        lines.append("Next 3 runs:")
        for r in runs:
            lines.append(f"  {r:%Y-%m-%d %H:%M}")
    return "\n".join(lines)


def render_json(schedule: Schedule) -> str:
    import json

    payload = {
        "expression": schedule.expression,
        "explanation": explain(schedule),
        "fields": {
            f.name: sorted(f.values) for f in schedule.fields()
        },
        "lint": [i.__dict__ for i in lint(schedule)],
        "next_runs": [r.isoformat() for r in next_runs(schedule, count=3)],
    }
    return json.dumps(payload, indent=2, ensure_ascii=False)
