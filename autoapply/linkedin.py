"""Playwright driver for LinkedIn Easy Apply.

LinkedIn changes its markup often. All selectors live in SEL at the top so they are easy to fix.
The bot runs in a visible browser, using a persistent profile where YOU log in manually.
"""
import random
import re
import time
from urllib.parse import quote_plus

from playwright.sync_api import TimeoutError as PWTimeout
from playwright.sync_api import sync_playwright

from .answers import answer_question
from .matcher import evaluate
from .report import Result

SEL = {
    "card": "a[href*='/jobs/view/']",
    "title": ".job-details-jobs-unified-top-card__job-title, h1",
    "company": ".job-details-jobs-unified-top-card__company-name",
    "location": ".job-details-jobs-unified-top-card__primary-description-container",
    "description": "#job-details, .jobs-description__content",
    "easy_apply_btn": "button.jobs-apply-button, button:has-text('Easy Apply')",
    "modal": "div.jobs-easy-apply-modal, div[role='dialog']",
    "question": "[data-test-form-element], .fb-dash-form-element, .jobs-easy-apply-form-section__grouping",
    "error": ".artdeco-inline-feedback--error, [data-test-form-element-error-messages]",
}

DANGER_URL = ("checkpoint", "challenge", "authwall", "captcha", "uas/login")
DANGER_TEXT = ("security verification", "let's do a quick security check", "unusual activity",
               "verify you're a human", "captcha", "your account has been restricted", "temporarily restricted")


class StopRun(Exception):
    """Raised when LinkedIn shows a CAPTCHA / verification / warning. Everything halts."""


class SkipJob(Exception):
    def __init__(self, status, reason, question=None):
        super().__init__(reason)
        self.status, self.reason, self.question = status, reason, question


def pause(rng):
    time.sleep(random.uniform(*rng))


class LinkedInBot:
    def __init__(self, cfg, profile, report, dry_run=False, list_only=False):
        self.cfg, self.profile, self.report = cfg, profile, report
        self.dry_run, self.list_only = dry_run, list_only
        self.approvals_left = cfg["approvals_required_first_n"]
        self.job_pause = cfg["pause_between_jobs_seconds"]
        self.field_pause = cfg["pause_between_fields_seconds"]
        self.avoid = list(cfg.get("avoid_companies", []))
        if profile.get("avoid companies", "none").lower() not in ("none", ""):
            self.avoid += [c.strip() for c in profile.get("avoid companies").split(",")]

    # ------------------------------------------------------------------ lifecycle
    def run(self):
        with sync_playwright() as pw:
            ctx = pw.chromium.launch_persistent_context(
                user_data_dir=str(self.report.out / "browser_profile"),
                headless=False, viewport={"width": 1366, "height": 850})
            self.page = ctx.pages[0] if ctx.pages else ctx.new_page()
            try:
                self._ensure_logged_in()
                self._search_loop()
            except StopRun as e:
                print(f"\n*** STOPPED: {e}\nLinkedIn needs your attention. Resolve it in the browser, "
                      "then re-run later (don't retry right away).")
                self.report.warnings.append(f"Run stopped early: {e}")
            finally:
                ctx.close()

    def _ensure_logged_in(self):
        self.page.goto("https://www.linkedin.com/feed/")
        self.page.wait_for_load_state("domcontentloaded")
        if any(k in self.page.url for k in ("login", "authwall")):
            input("Log in to LinkedIn in the browser window, then press Enter here... ")
        self._check_safety()

    def _check_safety(self):
        url = self.page.url.lower()
        if any(k in url for k in ("checkpoint", "challenge", "captcha")):
            raise StopRun(f"verification page detected ({self.page.url})")
        try:
            body = self.page.inner_text("body", timeout=3000).lower()
        except PWTimeout:
            return
        for t in DANGER_TEXT:
            if t in body:
                raise StopRun(f"LinkedIn warning/verification text detected: '{t}'")

    # ------------------------------------------------------------------ search
    def _search_url(self, keywords, location, start):
        c = self.cfg
        url = (f"https://www.linkedin.com/jobs/search/?keywords={quote_plus(keywords)}"
               f"&location={quote_plus(location)}&f_TPR={c['date_posted']}"
               f"&f_E={','.join(str(x) for x in c['experience_levels'])}&start={start}")
        if c["easy_apply_only"]:
            url += "&f_AL=true"
        return url

    def _search_loop(self):
        for kw in self.cfg["searches"]:
            for loc in self.cfg["locations"]:
                for page_no in range(self.cfg["max_pages_per_search"]):
                    if self.report.applied_count() >= self.cfg["max_applications_per_run"]:
                        print("Reached max applications for this run.")
                        return
                    self.page.goto(self._search_url(kw, loc, page_no * 25))
                    self.page.wait_for_load_state("domcontentloaded")
                    time.sleep(3)
                    self._check_safety()
                    ids = self._collect_job_ids()
                    if not ids:
                        break
                    for job_id in ids:
                        if self.report.applied_count() >= self.cfg["max_applications_per_run"]:
                            return
                        if job_id in self.report.seen:
                            continue
                        self._process_job(job_id)
                        if not self.list_only:
                            self.report.mark_seen(job_id)

    def _collect_job_ids(self):
        ids = []

        # LinkedIn currently exposes stable /jobs/view/<id>/ links even when
        # the old li[data-occludable-job-id] card wrapper is unavailable.
        links = self.page.locator(SEL["card"])
        for i in range(links.count()):
            link = links.nth(i)
            link.scroll_into_view_if_needed()
            href = link.get_attribute("href") or ""
            match = re.search(r"/jobs/view/(\d+)", href)
            if match and match.group(1) not in ids:
                ids.append(match.group(1))

        if ids:
            return ids

        cards = self.page.locator("li[data-occludable-job-id], [data-job-id]")
        for i in range(cards.count()):
            card = cards.nth(i)
            card.scroll_into_view_if_needed()
            jid = card.get_attribute("data-occludable-job-id") or card.get_attribute("data-job-id")
            if jid and jid not in ids:
                ids.append(jid)
        return ids

    # ------------------------------------------------------------------ one job
    def _text(self, selector, default=""):
        loc = self.page.locator(selector).first
        try:
            return re.sub(r"\s+", " ", loc.inner_text(timeout=4000)).strip()
        except PWTimeout:
            return default

    def _process_job(self, job_id):
        link = f"https://www.linkedin.com/jobs/view/{job_id}/"
        self.page.goto(link)
        self.page.wait_for_load_state("domcontentloaded")
        time.sleep(2)
        self._check_safety()
        title, company = self._text(SEL["title"]), self._text(SEL["company"])
        location = self._text(SEL["location"]).split("·")[0].strip()
        jd = self._text(SEL["description"])
        res = lambda status, reason="": Result(company, title, location, link, status, reason)

        decision = evaluate(title, company, jd, self.cfg, self.avoid)
        if not decision.apply:
            self.report.add(res("Skipped", decision.reason))
            return
        btn = self.page.locator(SEL["easy_apply_btn"]).first
        if btn.count() == 0 or "easy apply" not in btn.inner_text().lower():
            self.report.add(res("Skipped", "no Easy Apply button (external apply or already applied)"))
            return

        candidate = res("Eligible Easy Apply")
        self.report.add_candidate(candidate)
        if self.list_only:
            return

        pause(self.job_pause)
        try:
            self._easy_apply(btn, res)
        except SkipJob as s:
            self._discard()
            self.report.add(res(s.status, s.reason), question=s.question)
        except PWTimeout:
            self._discard()
            self.report.add(res("Skipped", "timeout / unexpected form layout"))
        pause(self.job_pause)

    # ------------------------------------------------------------------ the form
    def _easy_apply(self, btn, res):
        btn.click()
        modal = self.page.locator(SEL["modal"]).first
        modal.wait_for(timeout=10000)
        filled = []
        for _ in range(12):                                   # max steps in a form
            self._check_safety()
            self._fill_step(modal, filled)
            time.sleep(1)
            if modal.locator(SEL["error"]).count() and self._visible_errors(modal):
                raise SkipJob("Needs input", "form validation error", self._visible_errors(modal))
            submit = modal.get_by_role("button", name=re.compile(r"submit application", re.I))
            if submit.count():
                self._confirm_and_submit(submit.first, filled, res)
                return
            nxt = modal.get_by_role("button", name=re.compile(r"^(next|continue|review)", re.I))
            if nxt.count() == 0:
                raise SkipJob("Skipped", "could not find Next/Submit button")
            nxt.first.click()
            pause(self.field_pause)
        raise SkipJob("Skipped", "form too long (>12 steps)")

    def _visible_errors(self, modal):
        texts = []
        for e in modal.locator(SEL["error"]).all():
            if e.is_visible():
                texts.append(re.sub(r"\s+", " ", e.inner_text()).strip())
        return "; ".join(t for t in texts if t)

    def _label(self, el):
        for sel in ("legend", "label", ".fb-dash-form-element__label", "span[aria-hidden='true']"):
            loc = el.locator(sel).first
            if loc.count():
                txt = loc.inner_text().strip().split("\n")[0].strip()
                if txt:
                    return txt
        return ""

    def _fill_step(self, modal, filled):
        # resume upload: only when a file input is present
        for fi in modal.locator("input[type='file']").all():
            ctx = (fi.evaluate("e => e.closest('div,section,form')?.innerText || ''") or "").lower()
            if "resume" in ctx or "cv" in ctx:
                fi.set_input_files(self.cfg["resume_path"])
                filled.append(("Resume", self.cfg["resume_path"]))
            else:
                raise SkipJob("Needs input", "extra document upload requested", "Document upload: " + ctx[:80])

        for el in modal.locator(SEL["question"]).all():
            label = self._label(el)
            if not label:
                continue
            select, radios = el.locator("select"), el.locator("input[type='radio']")
            checks, area = el.locator("input[type='checkbox']"), el.locator("textarea")
            text = el.locator("input[type='text'], input[type='number'], input[type='tel'], input:not([type])")

            if select.count():
                opts = [o.inner_text().strip() for o in select.first.locator("option").all()]
                kind, options = "select", opts
            elif radios.count():
                options = [el.locator(f"label[for='{r.get_attribute('id')}']").inner_text().strip()
                           for r in radios.all()]
                kind = "radio"
            elif checks.count():
                if "follow" in label.lower():
                    continue                                    # never auto-follow companies
                raise SkipJob("Needs input", "checkbox/consent in form", f"Checkbox: {label}")
            elif area.count():
                kind, options = "textarea", []
            elif text.count():
                kind = "number" if text.first.get_attribute("type") == "number" or \
                    re.search(r"years?|ctc|lpa|days", label, re.I) else "text"
                options = []
                existing = text.first.input_value()
                if existing and re.search(r"email|phone|name|city|location", label, re.I):
                    continue                                    # trust LinkedIn's prefilled contact info
            else:
                continue

            ans = answer_question(label, kind, options, self.profile, self.cfg)
            if ans.needs_input:
                raise SkipJob("Needs input", f"unanswered: {label[:60]}", label)
            if ans.note:
                self.report.warnings.append(f"'{label}' -> {ans.value} ({ans.note})")
            self._apply_answer(el, kind, ans.value, select, radios, area, text)
            filled.append((label, ans.value))
            pause(self.field_pause)

    def _apply_answer(self, el, kind, value, select, radios, area, text):
        if kind == "select":
            select.first.select_option(label=value)
        elif kind == "radio":
            for r in radios.all():
                lab = el.locator(f"label[for='{r.get_attribute('id')}']")
                if lab.inner_text().strip().lower() == value.lower():
                    lab.click()
                    return
            raise SkipJob("Needs input", f"radio option '{value}' not found")
        elif kind == "textarea":
            area.first.fill(value)
        else:
            box = text.first
            box.fill("")
            box.fill(value)
            if box.get_attribute("role") == "combobox":          # typeahead (e.g. city)
                time.sleep(1.5)
                box.press("ArrowDown")
                box.press("Enter")

    # ------------------------------------------------------------------ submit
    def _confirm_and_submit(self, submit_btn, filled, res):
        if self.dry_run:
            raise SkipJob("Skipped", "dry run (form filled, not submitted)")
        if self.approvals_left > 0:
            print("\n----- REVIEW BEFORE SUBMIT -----")
            print(self.page.url)
            for q, a in filled:
                print(f"  {q[:70]:70} -> {a}")
            ok = input(f"Submit? ({self.approvals_left} approval(s) left this run) [y/N] ").strip().lower()
            self.approvals_left -= 1
            if ok != "y":
                raise SkipJob("Skipped", "declined at review")
        submit_btn.click()
        time.sleep(3)
        self._check_safety()
        body = self.page.inner_text("body").lower()
        if "application sent" in body or "your application was sent" in body:
            self.report.add(res("Applied"))
            self.page.keyboard.press("Escape")
        else:
            raise SkipJob("Skipped", "could not confirm submission - check manually")

    def _discard(self):
        try:
            self.page.get_by_role("button", name=re.compile(r"dismiss|close", re.I)).first.click(timeout=3000)
            self.page.get_by_role("button", name=re.compile(r"discard", re.I)).first.click(timeout=3000)
        except Exception:
            self.page.keyboard.press("Escape")
