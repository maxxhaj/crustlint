"""Turn a Crustdata error response into a cause and a next step (from the docs' error table)."""

from .schema import DOCS

_TABLE = [
    (400, None, "The request has an unsupported field or operator, a malformed filter, or a bad cursor or limit.",
     "Run the body through crustlint; for a bad cursor, restart without `cursor`. Not worth retrying as is."),
    (401, None, "The API key is missing or invalid.",
     "Send `authorization: Bearer <key>` with a valid key. Not worth retrying as is."),
    (402, "insufficient_credits", "The account is out of credits, or this key's monthly cap is used up.",
     "Stop and tell an operator: add credits or raise the key's cap. Don't retry."),
    (403, "fields", "The endpoint is allowed, but some `fields` aren't enabled for this key.",
     "Resend with a narrower `fields` list (the error's metadata lists `permitted_fields`). The same body fails again."),
    (403, None, "This key can't call this endpoint.",
     "A workspace admin has to grant the endpoint in the dashboard. Don't retry."),
    (413, None, "The request body is too large.", "Split the request into smaller batches."),
    (429, None, "Rate limit hit in the sliding window.",
     "Wait `Retry-After` (or `x-ratelimit-reset`) seconds plus jitter, then retry."),
    (500, None, "A server-side error.", "Retry with exponential backoff."),
    (503, None, "Realtime capacity is full, or geocoding / ranked search is unavailable.",
     "Retry with backoff; prefer the `Retry-After` header."),
]


def explain(status, error_type=None, message=""):
    msg = (message or "").lower()
    for code, kind, cause, fix in _TABLE:
        if code != status:
            continue
        if kind == "fields" and "access denied to fields" not in msg:
            continue
        if kind and kind not in ("fields",) and error_type and error_type != kind:
            continue
        retry = status in (429, 500, 503)
        return {"status": status, "cause": cause, "next_step": fix, "retry": retry, "doc": DOCS["errors"]}
    return {"status": status, "cause": "Not in Crustdata's documented error table.",
            "next_step": "Check the message and contact support.", "retry": False, "doc": DOCS["errors"]}
