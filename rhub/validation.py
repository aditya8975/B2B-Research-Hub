"""Contact-data validation: e-mail syntax & risk, URLs, phones, pattern inference.

Nothing here contacts a mailbox. The optional MX lookup only asks DNS whether the
domain can receive mail. Mailbox-level verification must be done with an approved
verification tool and recorded explicitly (see rhub.db.mark_verified).
"""
from __future__ import annotations

import difflib
import re
from dataclasses import dataclass, field

from . import config
from .normalize import clean_text, extract_domain, strip_accents

EMAIL_RE = re.compile(
    r"^(?P<local>[A-Za-z0-9!#$%&'*+/=?^_`{|}~-]+(?:\.[A-Za-z0-9!#$%&'*+/=?^_`{|}~-]+)*)"
    r"@(?P<domain>(?:[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?\.)+[A-Za-z]{2,63})$"
)

ROLE_LOCALS = {
    "info", "sales", "support", "admin", "contact", "hello", "office", "hr", "careers", "jobs",
    "marketing", "press", "media", "billing", "accounts", "enquiries", "inquiries", "team",
    "noreply", "no-reply", "donotreply", "webmaster", "postmaster", "help", "service", "legal",
}
DISPOSABLE_DOMAINS = {
    "mailinator.com", "10minutemail.com", "guerrillamail.com", "tempmail.com", "yopmail.com",
    "trashmail.com", "throwawaymail.com", "getnada.com", "sharklasers.com", "maildrop.cc",
}
FREE_PROVIDERS = {
    "gmail.com", "yahoo.com", "outlook.com", "hotmail.com", "live.com", "icloud.com", "aol.com",
    "proton.me", "protonmail.com", "rediffmail.com", "gmx.com", "yandex.com", "zoho.com",
}
COMMON_TYPOS = {"gmial.com": "gmail.com", "gmai.com": "gmail.com", "gamil.com": "gmail.com",
                "hotmial.com": "hotmail.com", "yaho.com": "yahoo.com", "outlok.com": "outlook.com"}


@dataclass
class EmailResult:
    email: str
    status: str                      # valid | risky | invalid | empty
    flags: list[str] = field(default_factory=list)
    suggestion: str = ""
    mx: str = "not checked"          # ok | none | not checked | error

    @property
    def flags_text(self) -> str:
        return "; ".join(self.flags)


def _mx_lookup(domain: str) -> str:
    try:
        import dns.resolver  # type: ignore
    except Exception:
        return "not checked"
    try:
        dns.resolver.resolve(domain, "MX", lifetime=3)
        return "ok"
    except (dns.resolver.NXDOMAIN, dns.resolver.NoAnswer):
        try:
            dns.resolver.resolve(domain, "A", lifetime=3)
            return "ok"
        except Exception:
            return "none"
    except Exception:
        return "error"


def validate_email(email: str, company_domain: str = "", check_mx: bool = False) -> EmailResult:
    """Classify an address as valid / risky / invalid with human-readable flags."""
    e = clean_text(email).lower().strip("<>;,")
    if not e:
        return EmailResult("", "empty", ["missing email"])

    flags: list[str] = []
    m = EMAIL_RE.match(e)
    if not m or len(e) > 254 or len(m.group("local")) > 64:
        sugg = ""
        if "@" in e:
            dom = e.split("@", 1)[1]
            close = difflib.get_close_matches(dom, list(FREE_PROVIDERS), n=1, cutoff=0.8)
            sugg = e.split("@")[0] + "@" + close[0] if close else ""
        return EmailResult(e, "invalid", ["bad syntax"], sugg)

    local, domain = m.group("local"), m.group("domain")
    tld = domain.rsplit(".", 1)[-1]
    if tld in config.INVALID_TLDS:
        return EmailResult(e, "invalid", [f"reserved TLD .{tld}"])

    suggestion = ""
    if domain in COMMON_TYPOS:
        suggestion = f"{local}@{COMMON_TYPOS[domain]}"
        return EmailResult(e, "invalid", ["probable domain typo"], suggestion)

    status = "valid"
    if local in ROLE_LOCALS:
        flags.append("role-based address"); status = "risky"
    if domain in DISPOSABLE_DOMAINS:
        flags.append("disposable domain"); status = "invalid"
    if domain in FREE_PROVIDERS:
        flags.append("personal/free mailbox (not a business address)"); status = "risky"
    cd = extract_domain(company_domain)
    if cd and domain != cd and not domain.endswith("." + cd) and domain not in FREE_PROVIDERS:
        flags.append(f"domain differs from company domain ({cd})"); status = "risky" if status == "valid" else status

    mx = "not checked"
    if check_mx and tld not in config.DEMO_TLDS:
        mx = _mx_lookup(domain)
        if mx == "none":
            flags.append("domain has no mail servers"); status = "invalid"
    return EmailResult(e, status, flags, suggestion, mx)


def validate_url(url: str) -> bool:
    u = clean_text(url)
    return bool(re.match(r"^(https?://)?([\w-]+\.)+[a-z]{2,}(/.*)?$", u, re.I))


def validate_linkedin(url: str) -> bool:
    return bool(re.match(r"^(https?://)?([a-z]{2,3}\.)?linkedin\.com/(in|company)/[\w\-%.]+/?", clean_text(url), re.I))


def validate_phone(phone: str) -> bool:
    digits = re.sub(r"\D", "", clean_text(phone))
    return 7 <= len(digits) <= 15


# ---------------------------------------------------------------------------
# E-mail pattern inference (research aid — outputs are *candidates*, never facts)
# ---------------------------------------------------------------------------
PATTERNS = {
    "first.last": lambda f, l: f"{f}.{l}",
    "firstlast": lambda f, l: f"{f}{l}",
    "flast": lambda f, l: f"{f[:1]}{l}",
    "first": lambda f, l: f"{f}",
    "first_last": lambda f, l: f"{f}_{l}",
    "firstl": lambda f, l: f"{f}{l[:1]}",
    "last.first": lambda f, l: f"{l}.{f}",
}


def _ascii(s: str) -> str:
    return re.sub(r"[^a-z]", "", strip_accents(clean_text(s)).lower())


def detect_pattern(first: str, last: str, email: str) -> str | None:
    f, l = _ascii(first), _ascii(last)
    if not f or not l or "@" not in email:
        return None
    local = email.split("@", 1)[0].lower()
    for name, fn in PATTERNS.items():
        if fn(f, l) == local:
            return name
    return None


def infer_company_pattern(known: list[tuple[str, str, str]]) -> tuple[str | None, float]:
    """known = [(first, last, email)] of *verified* contacts at one company."""
    hits = [p for p in (detect_pattern(*k) for k in known) if p]
    if not hits:
        return None, 0.0
    best = max(set(hits), key=hits.count)
    return best, hits.count(best) / len(known)


def suggest_email(first: str, last: str, domain: str, pattern: str) -> str:
    f, l = _ascii(first), _ascii(last)
    if not f or not l or pattern not in PATTERNS or not domain:
        return ""
    return f"{PATTERNS[pattern](f, l)}@{domain}"
