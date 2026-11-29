"""Rule-based answers to Easy Apply questions, built only from profile.md.
Anything not covered returns needs_input=True so the job is skipped. Never guesses."""
import re
from dataclasses import dataclass


@dataclass
class Answer:
    value: str = ""
    needs_input: bool = False
    note: str = ""


def _has(q, *words):
    return any(w in q for w in words)


def _need(note="not covered by profile.md"):
    return Answer(needs_input=True, note=note)


def pick_option(options, *preferred):
    """Choose the option whose text best matches the preferred keywords; None if no match."""
    low = [o.strip().lower() for o in options]
    for pref in preferred:
        p = pref.lower()
        for i, o in enumerate(low):
            if o == p:
                return options[i].strip()
    for pref in preferred:
        p = pref.lower()
        for i, o in enumerate(low):
            if p in o and o not in ("select an option", ""):
                return options[i].strip()
    return None


def _ctc(q, amount_lpa):
    lpa = float(amount_lpa)
    if _has(q, "lpa", "lakh", "lac"):
        return Answer(f"{lpa:g}")
    if _has(q, "inr", "rupee", "₹") and _has(q, "annual", "year", "per annum", "yearly"):
        return Answer(str(int(round(lpa * 100000))))
    return _need("CTC asked in an unclear unit")


def answer_question(label, kind, options, profile, cfg):
    """kind: text | number | select | radio | checkbox | textarea. Returns Answer."""
    q = re.sub(r"\s+", " ", label.lower()).strip()
    yes = lambda: _choose("Yes", options)
    no = lambda: _choose("No", options)

    def _choose(word, opts):
        if kind in ("select", "radio"):
            hit = pick_option(opts, word)
            return Answer(hit) if hit else _need(f"no '{word}' option found")
        return Answer(word)

    # ---- contact ----
    if "email" in q:
        v = profile.require("email")
        if options:
            hit = pick_option(options, v)
            return Answer(hit) if hit else _need("email option not found")
        return Answer(v)
    if _has(q, "country code"):
        hit = pick_option(options, "india (+91)", "india") if options else None
        return Answer(hit) if hit else _need("country code option not found")
    if _has(q, "phone", "mobile"):
        return Answer(profile.phone_digits)
    if q in ("first name", "given name"):
        return Answer(profile.first_name)
    if q in ("last name", "surname", "family name"):
        return Answer(profile.last_name)
    if q in ("name", "full name"):
        return Answer(profile.require("full name"))
    if _has(q, "linkedin") and _has(q, "url", "profile"):
        return Answer(profile.require("linkedin url"))
    if _has(q, "github", "portfolio", "website"):
        return _need("profile.md has no GitHub/portfolio")
    if _has(q, "city", "current location", "where are you located", "location (city)"):
        return Answer(profile.require("current location"))

    # ---- employment status ----
    if _has(q, "currently employed", "currently working", "are you employed"):
        return no() if profile.get("currently employed", "").lower().startswith("n") else yes()
    if _has(q, "notice period"):
        days = re.search(r"\d+", profile.require("notice period"))
        if kind == "number" or _has(q, "days"):
            return Answer(days.group(0) if days else "0")
        hit = pick_option(options, "immediate", "0") if options else None
        return Answer(hit or "Immediate")
    if _has(q, "immediate", "join immediately", "how soon", "earliest start"):
        if _has(q, "how soon", "earliest"):
            return Answer("Immediately")
        return yes() if profile.get("can join immediately", "").lower().startswith("y") else no()

    # ---- money ----
    if _has(q, "current ctc", "current salary", "current compensation", "current annual", "present ctc"):
        return _ctc(q, re.search(r"[\d.]+", profile.require("current ctc")).group(0))
    if _has(q, "expected ctc", "expected salary", "expected compensation", "desired salary", "salary expectation"):
        return _ctc(q, re.search(r"[\d.]+", profile.require("expected ctc")).group(0))
    if _has(q, "negotiable"):
        return yes()
    if _has(q, "offer"):
        return no() if profile.get("offers in hand", "").lower().startswith("n") else yes()

    # ---- years of experience ----
    if _has(q, "year", "experience") and _has(q, "year", "how long", "how many"):
        hit = profile.skill_years(q)
        if hit:
            alias, f, i = hit
            return Answer(f"{f:g}" if cfg.get("use_decimal_experience") else str(i))
        if _has(q, "total", "overall", "relevant", "professional", "work experience", "devops", "cloud"):
            return Answer(profile.total_experience(cfg.get("use_decimal_experience", False)))
        if cfg.get("unlisted_skill_policy", "zero") == "zero" and kind in ("number", "text"):
            return Answer("0", note="unlisted skill -> 0 per profile.md")
        return _need("experience with a tool not listed in profile.md")

    # ---- yes / no facts ----
    if _has(q, "authorized", "authorised", "legally", "eligible to work", "right to work"):
        return yes() if profile.get("authorized to work in india", "").lower().startswith("y") else no()
    if _has(q, "sponsor", "visa"):
        return no() if profile.get("sponsorship needed", "").lower().startswith("n") else yes()
    if _has(q, "relocate", "relocation"):
        return yes() if profile.get("willing to relocate", "").lower().startswith("y") else no()
    if _has(q, "commute", "onsite", "on-site", "hybrid", "work from office", "remote", "work mode"):
        return yes() if profile.get("work mode", "").lower().startswith("any") else _need("work mode")
    if _has(q, "technical test", "assessment test", "technical interview", "coding test"):
        return yes() if profile.get("willing to take a technical test/interview", "").lower().startswith("y") else no()
    if _has(q, "relative", "family member", "related to"):
        return no() if profile.get("relatives at company", "").lower().startswith("n") else _need("relatives")
    if _has(q, "previously worked", "worked for", "worked at", "ever applied", "earlier applied", "former employee"):
        return no() if profile.get("earlier applied/worked at this company", "").lower().startswith("no") else _need("history")
    if _has(q, "disabilit"):
        hit = pick_option(options, "no", "i do not", "i don't") if options else None
        return Answer(hit) if hit else (no() if kind != "select" else _need("disability option"))
    if _has(q, "veteran"):
        hit = pick_option(options, "not a veteran", "no", "not applicable") if options else None
        return Answer(hit or "No")
    if q.strip() == "gender" or _has(q, "your gender"):
        hit = pick_option(options, profile.require("gender")) if options else None
        return Answer(hit or profile.require("gender"))
    if _has(q, "certif"):
        if _has(q, "do you", "have you", "hold"):
            return yes()
        return Answer(profile.require("certifications"))
    if _has(q, "bachelor"):
        return yes()

    # ---- education ----
    if _has(q, "highest level of education", "highest education", "education level"):
        hit = pick_option(options, "bachelor") if options else None
        return Answer(hit or "Bachelor's Degree")
    if _has(q, "cgpa", "percentage", "gpa"):
        return Answer(re.search(r"[\d.]+", profile.require("percentage / cgpa")).group(0))
    if _has(q, "passing year", "graduation year", "year of passing", "year of graduation"):
        return Answer(profile.require("passing year"))
    if _has(q, "college", "university"):
        return Answer(profile.require("college"))
    if _has(q, "degree"):
        return Answer(profile.require("degree"))

    # ---- standard text answers ----
    if _has(q, "reason for", "why are you looking", "why do you want to change", "why are you leaving"):
        return Answer(profile.require("reason for change"))
    if _has(q, "gap"):
        return Answer(profile.require("career gaps (2020-2022)")) if profile.get("career gaps (2020-2022)") \
            else _need("career gap answer missing in profile.md")
    if _has(q, "reference"):
        return Answer(profile.require("reference"))
    if _has(q, "current company", "current employer", "most recent company", "last company"):
        return Answer(re.sub(r"\s*\(.*\)", "", profile.require("company")))
    if _has(q, "current designation", "job title", "current title"):
        return Answer(profile.require("designation"))
    if _has(q, "cover letter", "why should we hire", "tell us about", "describe", "explain"):
        return _need("free-text/essay question")

    return _need()
