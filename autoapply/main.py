"""CLI:
  python -m autoapply.main check            validate profile.md / config
  python -m autoapply.main explain "Q..."   see how a form question would be answered (offline)
  python -m autoapply.main run [--dry-run]  start the browser run
"""
import argparse
import sys
from pathlib import Path

import yaml

from .answers import answer_question
from .profile import load_profile
from .report import Report


def load_cfg(path):
    return yaml.safe_load(Path(path).read_text(encoding="utf-8"))


def main(argv=None):
    ap = argparse.ArgumentParser(prog="autoapply")
    ap.add_argument("command", choices=["check", "explain", "list", "run"])
    ap.add_argument("text", nargs="?", help="question text for 'explain'")
    ap.add_argument("--config", default="config.yaml")
    ap.add_argument("--dry-run", action="store_true", help="fill forms but never submit")
    ap.add_argument("--kind", default="text", choices=["text", "number", "select", "radio"])
    ap.add_argument("--options", default="", help="comma-separated options for select/radio")
    args = ap.parse_args(argv)

    cfg = load_cfg(args.config)
    profile = load_profile(cfg["profile_path"])

    if args.command == "check":
        missing = profile.missing_fields()
        print(f"Profile: {profile.get('full name')} | skills parsed: {len(profile.skills)}")
        if missing:
            print("Fill these in profile.md first:", ", ".join(missing))
            return 1
        if not Path(cfg["resume_path"]).exists():
            print("Resume not found at", cfg["resume_path"])
            return 1
        print("OK. Profile and resume look good.")
        return 0

    if args.command == "explain":
        opts = [o.strip() for o in args.options.split(",") if o.strip()]
        a = answer_question(args.text or "", args.kind, opts, profile, cfg)
        print("NEEDS INPUT -> job would be skipped" if a.needs_input else f"ANSWER: {a.value}",
              f"({a.note})" if a.note else "")
        return 0

    if args.command == "list":
        if profile.missing_fields():
            print("profile.md still has [FILL] fields:", ", ".join(profile.missing_fields()))
            return 1
        from .linkedin import LinkedInBot
        report = Report(cfg["output_dir"])
        bot = LinkedInBot(cfg, profile, report, dry_run=True, list_only=True)
        try:
            bot.run()
        finally:
            path = report.write()
            print(f"\nCandidate list written to {cfg['output_dir']}/candidates.csv")
            print(f"Report written to {path} and results.csv")
        return 0

    if profile.missing_fields():
        print("profile.md still has [FILL] fields:", ", ".join(profile.missing_fields()))
        return 1
    from .linkedin import LinkedInBot          # imported lazily so 'check'/'explain' need no browser
    report = Report(cfg["output_dir"])
    bot = LinkedInBot(cfg, profile, report, dry_run=args.dry_run)
    try:
        bot.run()
    finally:
        path = report.write()
        print(f"\nReport written to {path} and results.csv")
    return 0


if __name__ == "__main__":
    sys.exit(main())
