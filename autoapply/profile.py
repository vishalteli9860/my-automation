"""Parse profile.md into fields and per-skill years. profile.md is the single source of truth."""
import re
from pathlib import Path

NUM_RE = re.compile(r"^(\d+(?:\.\d+)?)\s*(?:\(\s*int\s*:\s*(\d+)\s*\))?$")

EXTRA_ALIASES = {
    "k8s": "kubernetes / eks",
    "kubernetes": "kubernetes / eks",
    "eks": "kubernetes / eks",
    "argo cd": "argocd",
    "argo": "argocd",
    "bash": "shell / bash scripting",
    "shell": "shell / bash scripting",
    "shell scripting": "shell / bash scripting",
    "bash scripting": "shell / bash scripting",
    "amazon web services": "aws",
    "ci cd": "ci/cd",
    "ci-cd": "ci/cd",
    "continuous integration": "ci/cd",
    "prometheus": "prometheus / grafana",
    "grafana": "prometheus / grafana",
    "github action": "github actions",
}


def is_missing(value):
    return value is None or not value.strip() or value.strip().startswith("[FILL")


class Profile:
    def __init__(self, fields, skills):
        self.fields = fields          # lowercase key -> value (str)
        self.skills = skills          # lowercase skill name -> (float years, int years)
        self.aliases = self._build_aliases()

    def _build_aliases(self):
        aliases = {}
        for name in self.skills:
            aliases[name] = name
            if " / " in name:
                for part in name.split(" / "):
                    aliases[part.strip()] = name
        for alias, target in EXTRA_ALIASES.items():
            if target in self.skills:
                aliases[alias] = target
        return aliases

    def get(self, key, default=None):
        value = self.fields.get(key.lower())
        return default if is_missing(value) else value.strip()

    def require(self, key):
        value = self.get(key)
        if value is None:
            raise KeyError(f"profile.md is missing a value for '{key}'")
        return value

    @property
    def first_name(self):
        return self.require("full name").split()[0]

    @property
    def last_name(self):
        return " ".join(self.require("full name").split()[1:])

    @property
    def phone_digits(self):
        digits = re.sub(r"\D", "", self.require("phone"))
        return digits[-10:] if len(digits) > 10 else digits

    def skill_years(self, text):
        """Find the earliest-mentioned known skill in `text`. Returns (alias, float, int) or None."""
        t = text.lower()
        best = None
        for alias, target in sorted(self.aliases.items(), key=lambda kv: -len(kv[0])):
            m = re.search(r"(?<![\w])" + re.escape(alias) + r"(?![\w])", t)
            if m and (best is None or m.start() < best[0]):
                best = (m.start(), alias, target)
        if not best:
            return None
        f, i = self.skills[best[2]]
        return best[1], f, i

    def total_experience(self, decimals):
        """'4 years 5 months' -> 4.5 or 4, following the profile's rule."""
        raw = self.get("total experience", "")
        m = re.search(r"(\d+)\s*years?(?:\s*(\d+)\s*months?)?", raw, re.I)
        if not m:
            raise KeyError("profile.md 'Total experience' not understood")
        years = int(m.group(1))
        months = int(m.group(2) or 0)
        if decimals:
            half = round((years + months / 12) * 2) / 2      # 4y5m -> 4.5, as profile.md says
            return f"{half:g}"
        return str(years)

    def missing_fields(self):
        return [k for k, v in self.fields.items() if v.strip().startswith("[FILL")]


def load_profile(path):
    fields, skills = {}, {}
    section, last_key = "", None
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if line.startswith("# "):
            section, last_key = line[2:].strip().lower(), None
            continue
        if not line.strip() or line.startswith("("):
            continue
        if line[0] in " \t" and last_key:       # continuation of previous value
            fields[last_key] = (fields[last_key] + " " + line.strip()).strip()
            continue
        # a line can hold two "k: v" pairs (e.g. "10th: 90%   12th: 66.67%"); keep the whole line
        m = re.match(r"^([^:]+):\s*(.*)$", line)
        if not m:
            continue
        key, value = m.group(1).strip().lower(), m.group(2).strip()
        if section.startswith("years of experience") and NUM_RE.match(value):
            nm = NUM_RE.match(value)
            f = float(nm.group(1))
            skills[key] = (f, int(nm.group(2)) if nm.group(2) else int(f))
            last_key = None
            continue
        fields[key] = value
        last_key = key
    return Profile(fields, skills)
