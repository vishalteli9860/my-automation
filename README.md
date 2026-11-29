# LinkedIn Easy Apply Assistant

Semi-automated Easy Apply for DevOps / Cloud / SRE roles. It reads **`data/profile.md`** as the only
source of truth, filters jobs against your rules, fills Easy Apply forms, and logs everything.
It follows your master prompt: never guess, stop on anything unusual, 15 applications max per run,
and you approve the first 3 submissions.

> **Risk, read once.** LinkedIn's User Agreement prohibits automated tools, and accounts that
> automate can be restricted. This tool lowers the risk (visible browser, your own logged-in
> session, 20-60 s pauses, 15/run, stops at any CAPTCHA/warning) but cannot remove it.
> Run it at most once a day, and don't retry straight after a warning.

## Setup

```bash
pip install -r requirements.txt
playwright install chromium
python -m autoapply.main check          # validates profile.md + resume
python -m unittest discover -s tests    # offline tests
```

## Use

```bash
# see how any form question would be answered (no browser needed)
python -m autoapply.main explain "How many years of experience do you have with Jenkins?" --kind number
python -m autoapply.main explain "Are you authorized to work in India?" --kind radio --options "Yes,No"

# first list eligible Easy Apply jobs without opening application forms
python -m autoapply.main list

# fill forms but never submit
python -m autoapply.main run --dry-run

# real run: you approve the first 3 submissions in the terminal
python -m autoapply.main run
```

A Chromium window opens with a saved profile. Log in to LinkedIn yourself the first time (the tool
never touches your password), press Enter in the terminal, and leave the window alone while it runs.

Outputs in `output/`: `report.md` (table + "Needs my input" + answers to review), `results.csv`,
`seen_jobs.json` (jobs already handled, so reruns don't repeat them).

## How it decides

| Step | Rule |
|---|---|
| Title | must contain a target keyword (devops, sre, cloud engineer, platform engineer...), no intern/trainee/etc. |
| Experience | first range in the JD near "experience"; skip if the minimum > 6 (7+ always skipped) or the upper bound < 4. No stated range = skipped (`apply_if_unstated`) |
| Skills | at least 4 of AWS, Terraform, Docker, Kubernetes, Jenkins, Linux, Python, Shell, Helm, Argo |
| Form questions | rules in `answers.py` built from profile.md; anything uncovered, essays, extra uploads, consent boxes = **skip + "Needs my input"** |

Skill-year questions use the integer from profile.md. Tools **not listed** in profile.md are answered
`0` (your profile rule) and flagged under "Review these answers"; set `unlisted_skill_policy: skip`
in `config.yaml` to skip those jobs instead. Your resume also mentions GitLab CI/CD, Azure DevOps, Docker
Compose, Kustomize, ELK, Loki: add them with real years to profile.md if you want them claimed.

## Known limits

- LinkedIn's markup changes. All selectors are in the `SEL` dict at the top of `autoapply/linkedin.py`;
  if a run skips everything with "unexpected form layout", fix them there. Start with `--dry-run`.
- The browser part has not been tested against live LinkedIn (no network where this was built).
  The matching, parsing and answering logic is covered by unit tests.
- Pauses of 20-60 s apply between jobs and major actions; field-level pauses are short (0.6-1.8 s).

## Layout

```
config.yaml          searches, filters, limits
data/profile.md      your facts (single source of truth)
data/resume.pdf      uploaded to each application
autoapply/profile.py   parse profile.md
autoapply/matcher.py   job eligibility
autoapply/answers.py   form-question answering
autoapply/linkedin.py  Playwright driver
autoapply/report.py    table + needs-input log
```
