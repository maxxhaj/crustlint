# crustlint

**A request doctor for Crustdata's search APIs.** Paste a `/company/search`, `/person/search` or `/job/search` request (JSON or a curl command). crustlint tells you what will fail or quietly return nothing, fixes what it safely can, re-checks the fixed request, and hands back a clean curl.

Built as a support tool: the questions a sales engineer or support person gets most ("why is this 400?", "why zero results?") are usually one of ~60 rules buried in the docs. crustlint knows them.

```
$ crustlint curl broken.sh
12 problem(s), 10 would fail or return nothing. Fixed 12 automatically.

ERROR filters.conditions[0].type: `contains` only works on company search; person search uses `(.)`.
  fixed: Changed to `(.)`.
ERROR filters.conditions[1].type: Crustdata writes this operator as `=>`.
  fixed: Changed to `=>`.
ERROR fields[0]: `experience.employment_details.current.company_name` is the filter path; results use `experience.employment_details.current.name`.
  fixed: Changed to `experience.employment_details.current.name`.
...
Self-check: the fixed request passes every rule.
```

## Use it

Python 3.9+, no dependencies, no API key, nothing leaves your machine.

```bash
pip install -e .
crustlint check body.json --api person      # a JSON body
crustlint curl request.sh                   # a pasted curl command ('-' reads stdin)
crustlint explain 403 "Access denied to fields: ..."   # what an error means and whether to retry
crustlint check body.json --api job --json  # machine-readable, for a bot or a support macro
```

Or from Python: `from crustlint import lint; report = lint("company", body)`.

The API key is masked as `$CRUSTDATA_API_KEY` in every curl crustlint prints.

## What it checks

- **Headers:** `x-api-version`, `Bearer` auth, content type.
- **Operators:** `>=`/`<=` → `=>`/`=<`; `contains` only on company search; text operators on numbers, dates and booleans; `= null` → `is_null`; `has_all` only on nested lists.
- **Groups:** lower-case `and`/`or`; no `or` on company search (rewritten to `in` when it can be); no negatives inside `all_of`; two exact matches on one field in a job `and`.
- **Fields:** unknown names with a "did you mean"; fields you can filter but not return (and the reverse); person `current.company_name` vs `current.name`.
- **Values:** `in` needs a list (comma strings are split); numbers sent as strings; `UK` → `GB` on jobs; `" OR "` typed inside a value; valid `open_to_cards` values.
- **Geo:** `distance` not `radius`, known units, polygons with 3+ points.
- **Sorts, limits, paging, aggregations:** per-API sort whitelists, `relevance` needs a text filter, ranked search takes no sorts and at most 100 results, cursor paging without a sort, group-by fields.
- **Errors:** `explain` maps 400/401/402/403/413/429/500/503 to a cause, a next step and whether a retry can help.

## How well it works (honest version)

`python3 tests/run_eval.py` runs 54 hand-written requests: 42 broken, each built from a rule or a "common mistake" in Crustdata's docs, and 12 correct ones.

| | Result |
|---|---|
| Broken requests where every expected problem was found | 42 / 42 |
| Broken requests fixed automatically and passing the re-check | 27 / 42 |
| Correct requests wrongly flagged with an error | 0 / 12 |

Read these with care: I wrote both the rules and the test cases from the same docs, so 42/42 mostly shows the rules are wired up, not that it catches every mistake a real customer makes. The 15 it doesn't auto-fix are ones where a fix means guessing intent (a field you can't filter on, an empty `in` list, a missing key), so it explains instead. The real test is a week of actual support tickets.

## Limits

- The schema was copied from docs.crustdata.com on **Dec 18, 2026** (API version `2025-11-01`). Field lists change; a field it calls unknown might just be new.
- It checks shape, not data: it can't tell you a company name is spelled wrong.
- Search APIs only; enrich and the other endpoints aren't covered yet.

## Layout

```
crustlint/schema.py   fields, operators and per-API rules, from the docs
crustlint/linter.py   the checks, the fixes and the re-check
crustlint/errors.py   error-code explanations
crustlint/curl.py     curl in, curl out (key masked)
crustlint/cli.py      command line
tests/                cases.json + run_eval.py, unit tests
```
