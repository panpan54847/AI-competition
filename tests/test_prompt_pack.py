"""Offline contract checks; they do not evaluate live Gemini output quality."""
import json
from pathlib import Path
import unittest

from prompts import career_prompts as pack


ROOT = Path(__file__).resolve().parents[1]


def case(slug="quick-demo"):
    return json.loads((ROOT / "examples" / slug / "preset.json").read_text(encoding="utf-8"))


def session(slug="quick-demo", number=1):
    c = case(slug)
    return dict(company_name=c["company_name"], job_title=c["job_title"], resume=c["resume_text"],
                jd=c["jd_text"], intel=c["intel"], round=number, history=[])


class PromptContractTests(unittest.TestCase):
    def test_same_job_different_resume_reaches_opening_and_followup(self):
        s = session()
        contrast = (ROOT / "docs/qa/contrast-resume.md").read_text(encoding="utf-8")
        # Compare actual data packets, not randomized model wording.
        packets = []
        for resume in (s["resume"], contrast):
            s["resume"] = resume
            a, x = pack.opening_request(s["company_name"], s["job_title"], resume, s["jd"])
            b, y = pack.interviewer_request(s, "I built the spreadsheet.")
            self.assertNotIn(resume, a + b)
            pair = [json.loads(x), json.loads(y)]
            self.assertTrue(all(p["resume"] == resume and p["jd"] == s["jd"] for p in pair))
            packets.append(pair)
        self.assertIn("48 late scans", packets[0][0]["resume"])
        self.assertIn("18 dispatch slots", packets[1][0]["resume"])
        self.assertNotIn("48 late scans", packets[1][1]["resume"])

    def test_stages_follow_answer_submissions_one_to_five(self):
        s = session("video-demo")
        for n, directive in enumerate((pack.RESUME, pack.RESUME, pack.COMPANY, pack.COMPANY, pack.CLOSE), 1):
            with self.subTest(round=n):
                s["round"] = n
                system, raw = pack.interviewer_request(s, "Synthetic answer")
                self.assertTrue(system.endswith(directive))
                self.assertEqual(json.loads(raw)["round"], n)

    def test_last_answer_is_present_once_even_if_route_appends_it_first(self):
        s = session()
        last = {"role": "user", "content": "I counted unique parcels."}
        s["history"] = [{"role":"interviewer","content":"What did you count?"}, last]
        prior = list(s["history"])
        payload = json.loads(pack.interviewer_request(s, last["content"])[1])
        self.assertEqual(payload["transcript"].count(last), 1)
        self.assertEqual(s["history"], prior)
        s["history"] = s["history"][:-1]
        self.assertEqual(json.loads(pack.interviewer_request(s, last["content"])[1])["transcript"][-1], last)
        self.assertEqual(len(s["history"]), 1)

    def test_coach_receives_the_actual_preceding_question_not_an_older_one(self):
        s = session("video-demo", 3)
        s["history"] = [
            {"role":"interviewer","content":"What did you count?"},
            {"role":"user","content":"Completions."},
            {"role":"interviewer","content":"Were the sessions randomized?"},
            {"role":"user","content":"No. The windows were different."},
        ]
        system, payload = pack.coach_request(s, s["history"][-1]["content"])
        packet = json.loads(payload)
        self.assertEqual(packet["question_just_answered"], s["history"][-2]["content"])
        self.assertEqual(packet["latest_answer"], s["history"][-1]["content"])
        self.assertEqual(packet["jd"], s["jd"])
        self.assertNotIn(packet["latest_answer"], system)
        s["history"] = []
        self.assertEqual(json.loads(pack.coach_request(s, "Not sure.")[1])["question_just_answered"], "")

    def test_unsourced_and_incomplete_items_cannot_seed_company_news(self):
        s = session(number=3)
        s["intel"] = [
            {"title":"Legacy case assertion","snippet":"Unsupported"},
            {"title":"Historical item","snippet":"Excerpt","source":"Fixture source","url":"https://example.invalid/a",
             "status":"source_snapshot","published_at":None},
            {"title":"No source","status":"retrieved_unverified","url":"https://example.invalid/b"},
        ]
        system, raw = pack.interviewer_request(s, "No evidence.")
        self.assertEqual(json.loads(raw)["company_evidence"], [])
        self.assertIn("Hypothetical scenario:", system)

    def test_dated_snapshot_stays_historical_and_unverified_headlines_stay_headlines(self):
        s = session(number=4)
        example = {"title":"Fixture title","source":"Synthetic source","url":"https://example.invalid/item",
                   "snippet":"Fixture excerpt","published_at":"2026-11-02T00:00:00Z"}
        s["intel"] = [dict(example,status="source_snapshot"),
                      dict(example,status="retrieved_unverified",published_at=None,indexed_at="2026-11-03"),
                      dict(example,status="cached_unverified")]
        rows = json.loads(pack.interviewer_request(s, "I would check the mix.")[1])["company_evidence"]
        self.assertEqual([r["status"] for r in rows],
                         ["source_snapshot","retrieved_unverified","cached_unverified"])
        self.assertEqual(rows[0]["publication_date"], "2026-11-02")
        self.assertEqual(rows[0]["historical_excerpt"], "Fixture excerpt")
        self.assertIsNone(rows[1]["publication_date"])
        self.assertTrue(all("historical_excerpt" not in row for row in rows[1:]))
        s["round"] = 1
        self.assertEqual(json.loads(pack.interviewer_request(s, "Opening answer")[1])["company_evidence"], [])

    def test_both_demo_presets_use_distinct_employers_and_no_news(self):
        q, v = case(), case("video-demo")
        self.assertNotEqual(q["company_name"], v["company_name"])
        for row, marker in ((q,"48 late scans"), (v,"96 completions")):
            self.assertEqual(set(row), {"company_name","job_title","resume_text","jd_text","intel"})
            self.assertIn(marker, row["resume_text"])
            self.assertIn(row["job_title"], row["jd_text"])
            self.assertEqual(row["intel"], [])


if __name__ == "__main__":
    unittest.main()
