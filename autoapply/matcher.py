"""Decide whether a job description is worth applying to. Pure functions: easy to test."""
import re
from dataclasses import dataclass

CORE_SKILLS = {
    "aws": [r"\baws\b", r"amazon web services"],
    "terraform": [r"terraform"],
    "docker": [r"docker"],
    "kubernetes": [r"kubernetes", r"\bk8s\b", r"\beks\b"],
    "jenkins": [r"jenkins"],
    "linux": [r"linux"],
    "python": [r"python"],
    "shell": [r"\bshell\b", r"\bbash\b"],
    "helm": [r"\bhelm\b"],
    "argo": [r"argo\s?cd", r"\bargo\b"],
}

RANGE_RE = re.compile(
    r"(\d{1,2}(?:\.\d)?)\s*(?:(?:-|–|—|to)\s*(\d{1,2}(?:\.\d)?)|(\+))?\s*(?:years?|yrs?)", re.I
)


@dataclass
class Decision:
    apply: bool
    reason: str = ""


def experience_ranges(jd):
    """Return list of (low, high|None) mentioned near the word 'experience'."""
    text = re.sub(r"\s+", " ", jd)
    out = []
    for m in RANGE_RE.finditer(text):
        window = text[max(0, m.start() - 80): m.end() + 80].lower()
        if "experience" not in window and "exp" not in window:
            continue
        lo = float(m.group(1))
        hi = float(m.group(2)) if m.group(2) else None
        if lo > 40 or (hi is not None and hi < lo):
            continue
        out.append((lo, hi))
    return out


def skill_hits(jd):
    t = jd.lower()
    return sorted(s for s, pats in CORE_SKILLS.items() if any(re.search(p, t) for p in pats))


def evaluate(title, company, jd, cfg, avoid_companies=()):
    t = title.lower()
    if any(w in t for w in cfg["title_must_not_contain_any"]):
        return Decision(False, "excluded title keyword")
    if not any(w in t for w in cfg["title_must_contain_any"]):
        return Decision(False, "title not in target list")
    if company and company.lower() in {c.lower() for c in avoid_companies}:
        return Decision(False, "company on avoid list")
    low_jd = jd.lower()
    for w in cfg["jd_deal_breakers"]:
        if w in low_jd:
            return Decision(False, f"deal-breaker in JD: '{w}'")

    ex = cfg["experience"]
    ranges = experience_ranges(jd)
    if ranges:
        lo, hi = ranges[0]
        if lo >= 7 or lo > ex["max_min_years"]:
            return Decision(False, f"needs {lo:g}+ years")
        if hi is not None and hi < ex["min_max_years"]:
            return Decision(False, f"experience range {lo:g}-{hi:g} too junior")
    elif not ex["apply_if_unstated"]:
        return Decision(False, "no experience requirement stated")

    hits = skill_hits(jd)
    if len(hits) < cfg["min_skill_matches"]:
        return Decision(False, f"only {len(hits)} skill matches ({', '.join(hits) or 'none'})")
    return Decision(True, f"{len(hits)} skills: {', '.join(hits)}")
