# Cadence

> **Cron Expression Validator & Explainer** — read a schedule at a glance, and catch the mistakes that silently fire at 3 AM.

A zero-dependency CLI that parses standard 5-field cron expressions, explains them in plain English, computes upcoming run times, and lints for ambiguous shapes that behave differently across cron implementations.

## The problem it solves

Cron syntax is compact but treacherous. `0 0 1 * MON` looks like "midnight on the 1st, Mondays" — but most cron implementations combine day-of-month and day-of-week with **OR**, so it actually fires on every Monday *and* the 1st of every month. A descending range `5-2`, a zero step `*/0`, or a typo like minute `60` can fail silently or behave unexpectedly. Cadence turns an opaque expression into something you can review in code review.

## Install

```bash
pip install -e .
```

Requires Python 3.9+. No runtime dependencies.

## Usage

```bash
# Validate + explain + show next 3 runs
cadence check "*/15 9-17 * * 1-5"

# JSON for tooling
cadence check "0 0 * * *" --format json

# CI gate: fail on any lint warning
cadence check "0 0 1 * MON" --fail-on-warning --no-next

# Macros work too
cadence explain @weekly
```

Example:

```
Cadence Cron Analysis
================================================
Expression : */15 9-17 * * 1-5
Explanation: Runs at minute 0, 15, 30, 45, of hour 9, 10, ... , on day-of-month every day-of-month, ...
Lint: clean

Next 3 runs:
  2026-12-16 09:00
  2026-12-16 09:15
  2026-12-16 09:30
```

Exit codes:

| Code | Meaning |
|---|---|
| `0` | Valid expression, no warnings (or gate not enabled) |
| `1` | Lint warnings present **and** `--fail-on-warning` was set |
| `2` | Invalid expression / usage error |

## Features

- 5 fields: minute, hour, day-of-month, month, day-of-week.
- Syntax: `*`, lists (`1,3,5`), ranges (`9-17`), steps (`*/15`, `9-17/2`), month/day names (`JAN`, `MON`), `7` normalized to Sunday.
- Macros: `@yearly`, `@annually`, `@monthly`, `@weekly`, `@daily`, `@midnight`, `@hourly`.
- Validation: range checks, positive steps, ascending ranges, unknown names, field count.
- Lint: flags `DOM_AND_DOW_RESTRICTED` (OR-semantics trap) and `VERY_FREQUENT` (every-minute) schedules.
- Next-run calculation uses Vixie-cron day matching (OR when both day fields are restricted).

## Roadmap

- [ ] timezone-aware next runs
- [ ] `@reboot` and extended 6/7-field syntax
- [ ] human-readable duration summary ("runs every 15 minutes on weekdays")

## License

MIT — see [LICENSE](LICENSE).
