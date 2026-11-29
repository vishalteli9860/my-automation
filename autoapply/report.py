import csv
import json
from dataclasses import dataclass, field, asdict
from pathlib import Path


@dataclass
class Result:
    company: str
    role: str
    location: str
    link: str
    status: str          # Applied | Skipped | Needs input
    reason: str = ""


class Report:
    def __init__(self, out_dir):
        self.out = Path(out_dir)
        self.out.mkdir(parents=True, exist_ok=True)
        self.results, self.candidates, self.needs_input, self.warnings = [], [], [], []
        self.seen_path = self.out / "seen_jobs.json"
        self.seen = set(json.loads(self.seen_path.read_text())) if self.seen_path.exists() else set()

    def mark_seen(self, job_id):
        self.seen.add(job_id)
        self.seen_path.write_text(json.dumps(sorted(self.seen)))

    def add(self, result, question=None):
        self.results.append(result)
        if question:
            self.needs_input.append((result.company, result.role, result.link, question))
        print(f"[{result.status}] {result.company} | {result.role} | {result.reason}")

    def applied_count(self):
        return sum(r.status == "Applied" for r in self.results)

    def write(self):
        with open(self.out / "candidates.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["Company", "Role", "Location", "Link", "Status"])
            for r in self.candidates:
                w.writerow([r.company, r.role, r.location, r.link, "Eligible Easy Apply"])

        with open(self.out / "applied.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["Company", "Role", "Location", "Link", "Applied At"])
            for r in self.results:
                if r.status == "Applied":
                    w.writerow([r.company, r.role, r.location, r.link, "Confirmed application sent"])

        with open(self.out / "results.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["Company", "Role", "Location", "Link", "Status", "Reason"])
            for r in self.results:
                w.writerow([r.company, r.role, r.location, r.link, r.status, r.reason])
        lines = ["| Company | Role | Location | Link | Status |", "|---|---|---|---|---|"]
        for r in self.results:
            status = r.status + (f" ({r.reason})" if r.reason and r.status != "Applied" else "")
            lines.append(f"| {r.company} | {r.role} | {r.location} | {r.link} | {status} |")
        lines += ["", "## Needs my input", ""]
        lines += [f"- **{c} - {r}**: {q} ({l})" for c, r, l, q in self.needs_input] or ["- (none)"]
        if self.warnings:
            lines += ["", "## Review these answers", ""] + [f"- {w}" for w in self.warnings]
        (self.out / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
        return self.out / "report.md"

    def add_candidate(self, result):
        if not any(c.link == result.link for c in self.candidates):
            self.candidates.append(result)

    def write_applied(self):
        with open(self.out / "applied.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["Company", "Role", "Location", "Link", "Status", "Reason"])
            for r in self.results:
                if r.status == "Applied":
                    w.writerow([r.company, r.role, r.location, r.link, r.status, r.reason])

    def write_candidates(self):
        with open(self.out / "candidates.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["Company", "Role", "Location", "Link"])
            for c in self.candidates:
                w.writerow([c.company, c.role, c.location, c.link])
