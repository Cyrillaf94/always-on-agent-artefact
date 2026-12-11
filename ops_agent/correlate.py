import re

from .data import parse_ts

STOPWORDS = {
    "the", "a", "an", "and", "or", "of", "to", "in", "on", "for", "is", "are", "be",
    "with", "at", "by", "from", "that", "this", "it", "as", "we", "our", "can",
    "not", "no", "if", "when", "then", "all", "any", "has", "have", "was", "were",
    "add", "new", "support", "service", "after", "before", "see", "use", "used",
    "customer", "users", "user", "issue", "error", "steps", "check", "cannot",
}

DOMAIN = {
    "checkout", "payment", "payments", "upload", "uploads", "url", "urls", "auth",
    "login", "guest", "signing", "session", "redis", "image", "images", "cdn",
    "502", "nullpointerexception", "ttl", "flag", "feature", "latency", "slow",
    "signature", "signed", "mobile", "gateway", "timeout",
}

_ALIASES = {"payments": "payment", "uploads": "upload", "urls": "url", "images": "image"}


def _tokens(text):
    out = set()
    for w in re.findall(r"[a-z0-9]+", text.lower()):
        w = _ALIASES.get(w, w)
        if len(w) > 2 and w not in STOPWORDS:
            out.add(w)
    return out


def _issue_text(issue):
    return f"{issue.get('title', '')} {issue.get('body', '')}"


def candidate_deploys(issue, deploys, window_hours=48):
    opened = parse_ts(issue["opened_at"])
    issue_tokens = _tokens(_issue_text(issue))
    results = []
    for d in deploys:
        age_h = (opened - parse_ts(d["deployed_at"])).total_seconds() / 3600
        if age_h < 0 or age_h > window_hours:
            continue
        dep_tokens = _tokens(
            f"{d['service']} {d.get('summary', '')} {' '.join(d.get('files_changed', []))}"
        )
        shared = issue_tokens & dep_tokens
        domain = shared & DOMAIN
        recency = 1 - age_h / window_hours
        score = recency + 1.0 * len(domain) + 0.25 * len(shared - domain)
        reasons = [f"deployed {age_h:.1f}h before issue opened"]
        if shared:
            reasons.append("keyword overlap: " + ", ".join(sorted(shared)))
        results.append({**d, "score": round(score, 3), "reasons": reasons})
    return sorted(results, key=lambda r: r["score"], reverse=True)


def match_runbooks(issue, runbooks):
    issue_tokens = _tokens(_issue_text(issue))
    ranked = []
    for name, text in runbooks.items():
        rb = _tokens(text)
        title_tokens = _tokens(name.replace("-", " ").replace(".md", ""))
        shared = issue_tokens & rb
        score = len(shared) + sum(1.0 for t in shared if t in DOMAIN)
        score += 3.0 * len(issue_tokens & title_tokens)
        score = score / (len(issue_tokens) ** 0.5 or 1)
        if score > 0:
            ranked.append((name, round(score, 3)))
    return sorted(ranked, key=lambda x: x[1], reverse=True)
