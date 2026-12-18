"""Find and fix mistakes in Crustdata search requests before they cost a call.

lint(api, body, headers) returns a Report: every problem found, a fixed copy
of the body, and the problems still left after the fixes (the self-check).
"""

import copy
import difflib
import json
from dataclasses import dataclass, field as dfield

from . import schema as S


@dataclass
class Issue:
    code: str
    severity: str          # "error" = the API rejects it or returns nothing; "warn" = likely wrong
    where: str
    message: str
    fix: str = ""
    fixed: bool = False
    doc: str = ""

    def as_dict(self):
        return self.__dict__.copy()


@dataclass
class Report:
    api: str
    issues: list = dfield(default_factory=list)
    fixed_body: dict = None
    fixed_headers: dict = None
    remaining: list = dfield(default_factory=list)

    @property
    def errors(self):
        return [i for i in self.issues if i.severity == "error"]

    def as_dict(self):
        return {"api": self.api, "issues": [i.as_dict() for i in self.issues],
                "fixed_body": self.fixed_body, "fixed_headers": self.fixed_headers,
                "remaining": [i.as_dict() for i in self.remaining]}


class _Linter:
    def __init__(self, api, body, headers):
        if api not in S.APIS:
            raise ValueError(f"unknown api {api!r}; expected one of {sorted(S.APIS)}")
        self.api = api
        self.spec = S.APIS[api]
        self.body = copy.deepcopy(body) if isinstance(body, dict) else body
        self.headers = None if headers is None else {k.lower(): v for k, v in headers.items()}
        self.issues = []
        self.doc = S.DOCS[api]

    # -- helpers ---------------------------------------------------------
    def add(self, code, sev, where, msg, fix="", fixed=False, doc=None):
        self.issues.append(Issue(code, sev, where, msg, fix, fixed, doc or self.doc))

    def ftype(self, f):
        return self.spec["fields"].get(f)

    def suggest(self, f):
        names = list(self.spec["fields"])
        # match on the last part first: "headcount" -> "headcount.total"
        hits = difflib.get_close_matches(f, names, n=3, cutoff=0.75)
        if not hits and "." not in f:
            hits = [n for n in names if n.endswith("." + f)][:3]
        return hits

    # -- top level -------------------------------------------------------
    def run(self):
        b = self.body
        if not isinstance(b, dict):
            self.add("body_not_object", "error", "body", "The request body must be a JSON object.")
            return
        self.check_headers()
        for k in list(b):
            if k not in self.spec["top_keys"]:
                near = difflib.get_close_matches(k, self.spec["top_keys"], n=1, cutoff=0.7)
                sev = "error" if self.spec.get("unknown_top_key_is_error") else "warn"
                if near and near[0] not in b:
                    b[near[0]] = b.pop(k)
                    self.add("unknown_top_key", sev, k, f"Unknown top-level key `{k}`.",
                             f"Renamed to `{near[0]}`.", True)
                else:
                    self.add("unknown_top_key", sev, k,
                             f"Unknown top-level key `{k}`; {self.spec['endpoint']} doesn't take it.",
                             "Removed it.", True)
                    b.pop(k)

        has_search = isinstance(b.get("search"), dict)
        if self.api == "company":
            if "filters" not in b and not has_search:
                self.add("missing_filters_or_search", "error", "body",
                         "Company search needs `filters`, `search`, or both.")
            if has_search and not str(b["search"].get("query", "")).strip():
                self.add("empty_search_query", "error", "search.query",
                         "`search.query` must be a non-empty string.")
            if has_search and b["search"].get("mode") not in (None, "hybrid", "lexical", "semantic"):
                self.add("bad_search_mode", "error", "search.mode",
                         "`search.mode` must be hybrid, lexical or semantic.",
                         "Set to hybrid (the default).", True)
                b["search"]["mode"] = "hybrid"
        elif self.api == "person" and "filters" not in b and not has_search:
            self.add("missing_filters", "error", "body", "Person search needs `filters`.")

        self.check_limit(has_search)
        if "filters" in b:
            b["filters"] = self.check_node(b["filters"], "filters", parent_op=None)
            if self.api == "job":
                self.check_same_field_and(b["filters"], "filters")
        self.check_sorts(has_search)
        self.check_fields()
        if self.api == "job":
            self.check_aggregations()
        if self.api == "person" and b.get("cursor") and not b.get("sorts"):
            self.add("cursor_without_sorts", "warn", "cursor",
                     "Paging without `sorts` can repeat or skip people between pages.",
                     "Send the same `sorts` on every page.")

    def check_headers(self):
        if self.headers is None:
            return
        h = self.headers
        if h.get("x-api-version") != S.API_VERSION:
            was = h.get("x-api-version")
            h["x-api-version"] = S.API_VERSION
            self.add("api_version_header", "error", "headers.x-api-version",
                     ("Missing `x-api-version` header." if was is None
                      else f"`x-api-version: {was}` isn't the documented version."),
                     f"Set `x-api-version: {S.API_VERSION}`.", True, S.DOCS["errors"])
        auth = h.get("authorization", "")
        if not auth:
            self.add("missing_auth", "error", "headers.authorization",
                     "Missing `authorization` header; the API returns 401.",
                     "Add `authorization: Bearer <your key>`.", doc=S.DOCS["errors"])
        elif not auth.lower().startswith("bearer "):
            h["authorization"] = "Bearer " + auth.split()[-1]
            self.add("auth_scheme", "error", "headers.authorization",
                     "The key must be sent as `Bearer <key>`.", "Added the Bearer prefix.", True,
                     S.DOCS["errors"])
        if "content-type" not in h:
            h["content-type"] = "application/json"
            self.add("content_type", "warn", "headers.content-type",
                     "No `content-type` header.", "Set `content-type: application/json`.", True)

    def check_limit(self, has_search):
        b = self.body
        for key in ("limit", "count"):
            if key not in b:
                continue
            v = b[key]
            if isinstance(v, str) and v.isdigit():
                b[key] = v = int(v)
                self.add("limit_type", "warn", key, f"`{key}` was a string.", "Made it a number.", True)
            if not isinstance(v, int) or isinstance(v, bool):
                self.add("limit_type", "error", key, f"`{key}` must be a whole number.")
                continue
            hi = self.spec["limit_max"]
            if self.api == "company" and has_search:
                hi = self.spec["ranked_limit_max"]
            lo = 0 if (self.api == "job" and self.body.get("aggregations")) else 1
            if not lo <= v <= hi:
                nv = max(lo, min(v, hi))
                b[key] = nv
                why = " with ranked `search`" if hi == 100 else ""
                self.add("limit_range", "error", key,
                         f"`{key}` must be {lo} to {hi}{why}; got {v}.",
                         f"Set to {nv}; page with `cursor` for more.", True)
            if self.api == "job" and v == 0 and not self.body.get("aggregations"):
                self.add("limit_zero", "warn", key,
                         "`limit: 0` returns no jobs; it's only useful with `aggregations`.")

    # -- filters ---------------------------------------------------------
    def check_node(self, n, where, parent_op):
        if isinstance(n, list):
            fixed = {"op": "and", "conditions": n}
            self.add("bare_list", "error", where,
                     "`filters` is a list; it must be one condition or a group.",
                     'Wrapped it in {"op": "and", "conditions": [...]}.', True)
            n = fixed
        if not isinstance(n, dict):
            self.add("bad_filter", "error", where, "A filter must be an object.")
            return n
        if "conditions" in n or ("op" in n and "field" not in n):
            return self.check_group(n, where, parent_op)
        return self.check_condition(n, where, parent_op)

    def check_group(self, g, where, parent_op):
        op = g.get("op")
        if isinstance(op, str) and op.lower() != op and op.lower() in self.spec["groups"]:
            g["op"] = op = op.lower()
            self.add("group_op_case", "error", f"{where}.op", "Group `op` must be lower case.",
                     f"Set to `{op}`.", True)
        conds = g.get("conditions")
        if not isinstance(conds, list) or not conds:
            self.add("empty_group", "error", f"{where}.conditions",
                     "A group needs a non-empty `conditions` list.")
            return g
        if op not in self.spec["groups"]:
            if op == "or" and self.api == "company":
                merged = self._or_to_in(conds)
                if merged:
                    self.add("company_or", "warn", f"{where}.op",
                             "`or` groups aren't documented for company search.",
                             f"Rewrote as one `in` on `{merged['field']}`.", True)
                    return self.check_condition(merged, where, parent_op)
                self.add("company_or", "warn", where,
                         "`or` groups aren't documented for company search, and these conditions "
                         "use different fields, so they can't become one `in`.",
                         "Run one request per branch and merge on crustdata_company_id.")
            else:
                self.add("bad_group_op", "error", f"{where}.op",
                         f"`op` must be one of {sorted(self.spec['groups'])}; got {op!r}.")
        if op == "all_of" and parent_op == "all_of":
            self.add("nested_all_of", "error", where, "`all_of` can't contain another `all_of`.")
        g["conditions"] = [self.check_node(c, f"{where}.conditions[{i}]", op)
                           for i, c in enumerate(conds)]
        return g

    @staticmethod
    def _or_to_in(conds):
        if all(isinstance(c, dict) and c.get("type") in ("=", "==") for c in conds):
            fields = {c.get("field") for c in conds}
            if len(fields) == 1:
                return {"field": fields.pop(), "type": "in",
                        "value": [c.get("value") for c in conds]}
        return None

    def check_condition(self, c, where, parent_op):
        # wrong key names
        for wrong, right in (("operator", "type"), ("op", "type"), ("column", "field"),
                             ("key", "field"), ("values", "value")):
            if wrong in c and right not in c:
                c[right] = c.pop(wrong)
                self.add("condition_key", "error", where,
                         f"Conditions use `{right}`, not `{wrong}`.", f"Renamed `{wrong}`.", True)
        f, op = c.get("field"), c.get("type")
        if not isinstance(f, str):
            self.add("missing_field", "error", where, "Condition has no `field`.")
            return c
        # field
        t = self.ftype(f)
        if t is None:
            if f in self.spec.get("not_filterable", ()):
                self.add("not_filterable", "error", f"{where}.field",
                         f"`{f}` exists in results but can't be filtered on.")
                return c
            if self.api == "company" and f.startswith("roles."):
                self.add("unknown_department", "error", f"{where}.field",
                         f"`{f}` isn't a known roles field. Departments are: "
                         + ", ".join(S._DEPARTMENTS) + ".")
                return c
            hits = self.suggest(f)
            if len(hits) == 1 or (hits and difflib.SequenceMatcher(None, f, hits[0]).ratio() > 0.9):
                c["field"] = f = hits[0]
                t = self.ftype(f)
                self.add("unknown_field", "error", f"{where}.field",
                         f"Unknown field; did you mean `{f}`?", f"Changed to `{f}`.", True)
            else:
                tip = f" Close matches: {', '.join('`'+h+'`' for h in hits)}." if hits else ""
                self.add("unknown_field", "error", f"{where}.field",
                         f"`{f}` isn't a filterable {self.api} field.{tip}")
                return c
        # operator
        if not isinstance(op, str):
            self.add("missing_type", "error", where, "Condition has no `type` (operator).")
            return c
        key = op.strip().lower()
        if op not in S.ALL_OPS and key in S.OP_FIXES:
            new = S.OP_FIXES[key]
            c["type"] = op = new
            self.add("bad_operator", "error", f"{where}.type",
                     f"Crustdata writes this operator as `{new}`.", f"Changed to `{new}`.", True)
        if op in ("contains", "not_contains") and "contains" not in self.spec["ops"]:
            new = "(.)" if op == "contains" else "(!)"
            c["type"] = op = new
            self.add("contains_unsupported", "error", f"{where}.type",
                     f"`contains` only works on company search; {self.api} search uses `{new}`.",
                     f"Changed to `{new}`.", True)
        if op not in self.spec["ops"]:
            self.add("bad_operator", "error", f"{where}.type", f"Unknown operator {op!r}.")
            return c
        v = c.get("value")

        # operator against field type
        if op in S.TEXT_OPS and t in ("i", "n", "d", "b", "g"):
            self.add("text_op_on_non_text", "error", where,
                     f"`{op}` is a text match, but `{f}` holds "
                     f"{ {'i':'whole numbers','n':'numbers','d':'dates','b':'true/false','g':'geo points'}[t] }.",
                     "Use =, in, or a range like => / =<.")
        if t == "o" and op not in S.NULL_OPS:
            self.add("roles_compare", "error", where,
                     f"`{f}` only takes is_null / is_not_null.")
        if op in S.GEO_OPS:
            geo = self.spec.get("geo_fields")
            if geo is not None and f not in geo:
                self.add("geo_on_non_geo", "error", where,
                         f"Geo operators only work on {', '.join('`'+g+'`' for g in sorted(geo))}.")
            self.check_geo(op, v, where)
        if op == "has_all":
            ok = f.startswith(self.spec["has_all_prefixes"]) or (self.api == "person" and t == "S")
            if not ok:
                self.add("has_all_field", "error", where,
                         f"`has_all` doesn't work on `{f}`; it's for nested list fields.",
                         "Use `in` for any-of, or several `=` conditions.")
            if not isinstance(v, list) or not v:
                self.add("has_all_value", "error", f"{where}.value", "`has_all` needs a non-empty list.")
        if self.api == "job" and op in S.TEXT_OPS and f.startswith("technographics."):
            self.add("text_op_on_tech", "error", where,
                     "Text operators don't work on technographics lists.",
                     "Use `=`, `in` or `has_all`.")
        if parent_op == "all_of" and (op in S.NEGATIVE_OPS or op == "has_all"):
            self.add("negative_in_all_of", "error", where,
                     f"`all_of` only takes positive conditions; `{op}` isn't allowed inside it.",
                     "Move it to an `and` group around the `all_of`.")

        # values
        if op in ("in", "not_in"):
            if isinstance(v, str):
                parts = [p.strip() for p in v.split(",")] if "," in v else [v]
                c["value"] = v = parts
                self.add("in_value_string", "error", f"{where}.value",
                         f"`{op}` needs a list, not a string.",
                         f"Changed to {json.dumps(parts)}.", True)
            elif not isinstance(v, list):
                c["value"] = v = [v]
                self.add("in_value_scalar", "error", f"{where}.value",
                         f"`{op}` needs a list.", "Wrapped the value in a list.", True)
            elif not v:
                self.add("in_value_empty", "error", f"{where}.value", f"`{op}` list is empty.")
        if op in S.NULL_OPS and "value" in c and v not in (None, True):
            if self.api == "job" and op == "is_null" and v == "":
                c["type"], c["value"] = "=", ""
                self.add("is_null_empty_string", "warn", where,
                         "`is_null` doesn't match empty strings in job search.",
                         'Changed to `= ""`.', True)
            else:
                c.pop("value")
                self.add("null_op_value", "warn", f"{where}.value",
                         f"`{op}` takes no value; it was ignored.", "Removed the value.", True)
        if op in ("=", "!=") and v is None and "value" in c:
            c["type"] = "is_null" if op == "=" else "is_not_null"
            c.pop("value")
            self.add("eq_null", "error", where, "Comparing to null doesn't match missing values.",
                     f"Changed to `{c['type']}`.", True)
        if op in S.COMPARE_OPS and t in ("i", "n") and isinstance(v, str):
            num = v.replace(",", "").replace("_", "").strip()
            try:
                c["value"] = int(num) if num.lstrip("-").isdigit() else float(num)
                self.add("number_as_string", "warn", f"{where}.value",
                         "A number was sent as a string.", "Made it a number.", True)
            except ValueError:
                self.add("number_as_string", "error", f"{where}.value",
                         f"`{f}` needs a number; got {v!r}.")
        if isinstance(v, str) and op not in S.TEXT_OPS and (" OR " in v or " AND " in v):
            if op == "=" and " OR " in v:
                c["type"], c["value"] = "in", [p.strip() for p in v.split(" OR ")]
                self.add("boolean_in_value", "error", f"{where}.value",
                         "Boolean words inside a value are matched as text, not logic.",
                         "Split into an `in` list.", True)
            else:
                self.add("boolean_in_value", "error", f"{where}.value",
                         "Boolean words inside a value are matched as text, not logic.",
                         "Use an `in` list or an and/or group.")

        # field-specific rules from the docs
        vals = c.get("value") if isinstance(c.get("value"), list) else [c.get("value")]
        if self.api == "job" and S.COUNTRY_FIELDS.search(f) and "UK" in vals:
            new = ["GB" if x == "UK" else x for x in vals]
            c["value"] = new if isinstance(c["value"], list) else new[0]
            self.add("uk_country", "error", f"{where}.value",
                     "`UK` isn't a valid country code here.", "Changed to `GB`.", True)
        if self.api == "company" and f.startswith("revenue.estimated.") and op in S.NULL_OPS:
            self.add("revenue_zero_is_null", "warn", where,
                     "Revenue bounds use 0 for 'no estimate', so null checks miss those rows.",
                     "Use `> 0` to keep only companies with an estimate.")
        if self.api == "person" and f == "professional_network.open_to_cards":
            bad = [x for x in vals if x is not None and x not in self.spec["open_to_cards"]]
            if bad:
                self.add("open_to_cards_value", "error", f"{where}.value",
                         f"`open_to_cards` takes CAREER_INTEREST, HIRING_MANAGER or VOLUNTEERING; "
                         f"got {bad}.")
        if (self.api == "person" and f in ("education.schools.start_year", "education.schools.end_year")
                and op not in ("=", "<", "=<", ">", "=>", "is_null", "is_not_null")):
            self.add("year_operator", "error", where,
                     f"`{f}` only takes =, <, =<, >, =>, is_null or is_not_null.")
        if self.api == "job" and f == "company.locations.city":
            self.add("job_company_city", "warn", where, "`company.locations.city` is always null.",
                     "Filter on `location.city` instead.")
        return c

    def check_geo(self, op, v, where):
        if not isinstance(v, dict):
            self.add("geo_value", "error", f"{where}.value", f"`{op}` needs an object value.")
            return
        if op == "geo_polygon":
            pts = v.get("points")
            if not isinstance(pts, list) or len({tuple(p) for p in pts if isinstance(p, list)}) < 3:
                self.add("geo_polygon_points", "error", f"{where}.value.points",
                         "`geo_polygon` needs at least 3 distinct [lat, lng] points.")
            elif len(pts) > 1000:
                self.add("geo_polygon_points", "error", f"{where}.value.points",
                         "`geo_polygon` takes at most 1,000 points.")
            return
        if "location" not in v and "lat_lng" not in v:
            self.add("geo_center", "error", f"{where}.value", f"`{op}` needs `location` or `lat_lng`.")
        for wrong in ("radius", "dist"):
            if wrong in v and "distance" not in v:
                v["distance"] = v.pop(wrong)
                self.add("geo_distance_key", "error", f"{where}.value",
                         f"The radius key is `distance`, not `{wrong}`.", "Renamed it.", True)
        d = v.get("distance")
        if not isinstance(d, (int, float)) or isinstance(d, bool) or d <= 0:
            self.add("geo_distance", "error", f"{where}.value.distance",
                     "`distance` is required and must be a positive number.")
        u = v.get("unit")
        if u is not None and u not in S.GEO_UNITS:
            fix = {"kms": "km", "kilometers": "km", "kilometres": "km", "mile": "mi"}.get(str(u).lower())
            if fix:
                v["unit"] = fix
                self.add("geo_unit", "error", f"{where}.value.unit", f"Unknown unit {u!r}.",
                         f"Changed to `{fix}`.", True)
            else:
                self.add("geo_unit", "error", f"{where}.value.unit",
                         f"Unit must be one of {sorted(S.GEO_UNITS)}.")

    def check_same_field_and(self, n, where):
        """Job search: two exact matches on one field inside `and` return nothing."""
        if not isinstance(n, dict) or "conditions" not in n:
            return
        if n.get("op") == "and":
            seen = {}
            for i, c in enumerate(n["conditions"]):
                if (isinstance(c, dict) and c.get("type") == "=" and isinstance(c.get("field"), str)
                        and not c["field"].startswith("technographics.")):
                    seen.setdefault(c["field"], []).append(i)
            for fld, idx in seen.items():
                if len(idx) > 1:
                    vals = [n["conditions"][i]["value"] for i in idx]
                    keep = [c for i, c in enumerate(n["conditions"]) if i not in idx]
                    keep.append({"field": fld, "type": "in", "value": vals})
                    n["conditions"] = keep
                    self.add("and_same_field", "error", where,
                             f"Two exact matches on `{fld}` inside `and` can never both be true, "
                             "so this returns zero jobs.",
                             f"Merged into one `in` on `{fld}` (any of {vals}).", True)
        for i, c in enumerate(n.get("conditions", [])):
            self.check_same_field_and(c, f"{where}.conditions[{i}]")

    # -- sorts, fields, aggregations --------------------------------------
    def check_sorts(self, has_search):
        b = self.body
        if "sorts" not in b:
            return
        sorts = b["sorts"]
        if isinstance(sorts, dict):
            b["sorts"] = sorts = [sorts]
            self.add("sorts_not_list", "error", "sorts", "`sorts` must be a list.",
                     "Wrapped it in a list.", True)
        if self.api == "company" and has_search and sorts:
            b.pop("sorts")
            self.add("sort_with_search", "error", "sorts",
                     "Company search can't sort when `search` is used; results come ranked.",
                     "Removed `sorts`.", True)
            return
        keep = []
        for i, s in enumerate(sorts):
            w = f"sorts[{i}]"
            if not isinstance(s, dict) or "field" not in s:
                self.add("bad_sort", "error", w, "Each sort needs `field` and `order`.")
                continue
            o = s.get("order")
            if o not in ("asc", "desc"):
                new = {"ascending": "asc", "descending": "desc", "asc": "asc", "desc": "desc",
                       "1": "asc", "-1": "desc"}.get(str(o).lower())
                if new:
                    s["order"] = new
                    self.add("sort_order", "error", f"{w}.order", f"`order` must be asc or desc.",
                             f"Changed to `{new}`.", True)
                else:
                    self.add("sort_order", "error", f"{w}.order", "`order` must be asc or desc.")
            f = s["field"]
            if f not in self.spec["sortable"]:
                tip = ""
                if self.api == "job":
                    tip = " For stable paging, sort on `metadata.date_added`."
                self.add("unsortable", "error", f"{w}.field",
                         f"`{f}` can't be sorted on (400 'Unsupported sort field').{tip}",
                         "Removed this sort.", True)
                continue
            if self.api == "job" and f == "relevance" and not self._has_text_condition(b.get("filters")):
                self.add("relevance_without_text", "error", f"{w}.field",
                         "Sorting by `relevance` needs a text condition in `filters`.",
                         "Removed this sort.", True)
                continue
            keep.append(s)
        b["sorts"] = keep
        if not keep:
            b.pop("sorts")

    def _has_text_condition(self, n):
        if isinstance(n, dict):
            if "conditions" in n:
                return any(self._has_text_condition(c) for c in n["conditions"])
            return n.get("type") in S.TEXT_OPS
        return False

    def check_fields(self):
        fl = self.body.get("fields")
        if fl is None:
            return
        if not isinstance(fl, list):
            self.add("fields_not_list", "error", "fields", "`fields` must be a list.")
            return
        out = []
        for i, f in enumerate(fl):
            twin = self.spec.get("field_twins", {}).get(f)
            if twin:
                self.add("filter_path_in_fields", "error", f"fields[{i}]",
                         f"`{f}` is the filter path; results use `{twin}`.",
                         f"Changed to `{twin}`.", True)
                out.append(twin)
                continue
            if f in self.spec.get("filter_only_fields", ()):
                self.add("filter_only_in_fields", "error", f"fields[{i}]",
                         f"`{f}` can be filtered on but not returned (400).", "Removed it.", True)
                continue
            out.append(f)
        self.body["fields"] = out

    def check_aggregations(self):
        aggs = self.body.get("aggregations")
        if aggs is None:
            return
        for i, a in enumerate(aggs if isinstance(aggs, list) else []):
            w = f"aggregations[{i}]"
            if a.get("type") not in ("count", "group_by"):
                self.add("agg_type", "error", f"{w}.type", "Aggregation `type` is count or group_by.")
            if a.get("type") == "group_by":
                if not a.get("field"):
                    self.add("group_by_field", "error", w, "`group_by` needs a `field`.")
                elif a["field"] not in self.spec["groupable"]:
                    self.add("group_by_field", "error", f"{w}.field",
                             f"Can't group by `{a['field']}`. Groupable: "
                             + ", ".join(sorted(self.spec["groupable"])) + ".")
            size = a.get("size")
            if size is not None and not (isinstance(size, int) and 1 <= size <= 1000):
                a["size"] = max(1, min(int(size), 1000)) if isinstance(size, (int, float)) else 100
                self.add("agg_size", "error", f"{w}.size", "`size` must be 1 to 1000.",
                         f"Set to {a['size']}.", True)


def lint(api, body, headers=None):
    """Lint a request. Fixes what it safely can, then re-lints the fixed body."""
    first = _Linter(api, body, headers)
    first.run()
    rep = Report(api, first.issues, first.body, first.headers)
    second = _Linter(api, first.body, first.headers)
    second.run()
    rep.remaining = [i for i in second.issues if i.severity == "error"]
    return rep
