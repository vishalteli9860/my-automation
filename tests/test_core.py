import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import yaml  # noqa: E402

from autoapply.answers import answer_question  # noqa: E402
from autoapply.matcher import evaluate, experience_ranges  # noqa: E402
from autoapply.profile import load_profile  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
CFG = yaml.safe_load((ROOT / "config.yaml").read_text())
PROF = load_profile(ROOT / "data" / "profile.md")

GOOD_JD = ("We need an AWS DevOps Engineer with 3-6 years of experience. Terraform, Docker, "
           "Kubernetes, Jenkins, Linux, Python and Helm required.")


def ans(q, kind="text", options=()):
    return answer_question(q, kind, list(options), PROF, CFG)


class ProfileTests(unittest.TestCase):
    def test_parse(self):
        self.assertEqual(PROF.get("full name"), "Vishal Teli")
        self.assertEqual(PROF.skills["aws"], (4.3, 4))
        self.assertEqual(PROF.skills["python"], (3.0, 3))
        self.assertEqual(PROF.phone_digits, "9860874684")
        self.assertEqual(PROF.missing_fields(), [])

    def test_total_experience(self):
        self.assertEqual(PROF.total_experience(False), "4")
        self.assertEqual(PROF.total_experience(True), "4.5")


class MatcherTests(unittest.TestCase):
    def test_ranges(self):
        self.assertEqual(experience_ranges("3-6 years of experience")[0], (3.0, 6.0))
        self.assertEqual(experience_ranges("5+ years experience in AWS")[0][0], 5.0)
        self.assertEqual(experience_ranges("4 to 7 yrs experience")[0], (4.0, 7.0))

    def test_apply(self):
        self.assertTrue(evaluate("AWS DevOps Engineer", "Acme", GOOD_JD, CFG).apply)

    def test_skip_senior(self):
        jd = GOOD_JD.replace("3-6 years", "8+ years")
        self.assertFalse(evaluate("DevOps Engineer", "Acme", jd, CFG).apply)

    def test_skip_junior_range(self):
        jd = GOOD_JD.replace("3-6 years", "1-3 years")
        self.assertFalse(evaluate("DevOps Engineer", "Acme", jd, CFG).apply)

    def test_skip_unrelated(self):
        self.assertFalse(evaluate("Java Developer", "Acme", GOOD_JD, CFG).apply)
        self.assertFalse(evaluate("DevOps Intern", "Acme", GOOD_JD, CFG).apply)

    def test_skip_few_skills(self):
        jd = "DevOps role, 4 years experience. Strong Azure and Ansible."
        self.assertFalse(evaluate("DevOps Engineer", "Acme", jd, CFG).apply)

    def test_unstated_experience_skipped_by_default(self):
        jd = "DevOps role. AWS Terraform Docker Kubernetes Jenkins Linux."
        self.assertFalse(evaluate("DevOps Engineer", "Acme", jd, CFG).apply)


class AnswerTests(unittest.TestCase):
    def test_experience(self):
        self.assertEqual(ans("How many years of experience do you have with Terraform?", "number").value, "4")
        self.assertEqual(ans("Years of experience with Python?", "number").value, "3")
        self.assertEqual(ans("How many years of experience with AWS?", "number").value, "4")
        self.assertEqual(ans("Years of experience in Argo CD", "number").value, "4")
        self.assertEqual(ans("Total years of experience in DevOps?", "number").value, "4")

    def test_unlisted_tool_is_zero_with_note(self):
        a = ans("How many years of experience do you have with Splunk?", "number")
        self.assertEqual(a.value, "0")
        self.assertTrue(a.note)

    def test_unlisted_tool_skip_policy(self):
        cfg = dict(CFG, unlisted_skill_policy="skip")
        a = answer_question("How many years of experience do you have with Splunk?", "number", [], PROF, cfg)
        self.assertTrue(a.needs_input)

    def test_yes_no(self):
        self.assertEqual(ans("Are you legally authorized to work in India?", "radio", ["Yes", "No"]).value, "Yes")
        self.assertEqual(ans("Will you now or in the future require sponsorship?", "radio", ["Yes", "No"]).value, "No")
        self.assertEqual(ans("Are you currently employed?", "radio", ["Yes", "No"]).value, "No")
        self.assertEqual(ans("Are you willing to relocate?", "radio", ["Yes", "No"]).value, "Yes")
        self.assertEqual(ans("Can you join immediately?", "radio", ["Yes", "No"]).value, "Yes")

    def test_money_and_notice(self):
        self.assertEqual(ans("What is your expected CTC (in LPA)?", "number").value, "9")
        self.assertEqual(ans("Current CTC in lakhs", "number").value, "4.14")
        self.assertEqual(ans("Notice period (in days)", "number").value, "0")
        self.assertTrue(ans("What is your expected salary?", "text").needs_input)   # unclear unit

    def test_unknown_and_essay_need_input(self):
        self.assertTrue(ans("Describe a time you reduced cloud cost", "textarea").needs_input)
        self.assertTrue(ans("What is your GitHub profile URL?").needs_input)
        self.assertTrue(ans("Do you have a security clearance?", "radio", ["Yes", "No"]).needs_input)

    def test_contact_and_select(self):
        self.assertEqual(ans("Phone number").value, "9860874684")
        self.assertEqual(ans("Phone country code", "select", ["Select an option", "India (+91)", "US (+1)"]).value,
                         "India (+91)")
        self.assertEqual(ans("Gender", "select", ["Select", "Male", "Female"]).value, "Male")

    def test_gap(self):
        self.assertIn("non-IT", ans("Please explain the gap in your career", "textarea").value)


if __name__ == "__main__":
    unittest.main()
