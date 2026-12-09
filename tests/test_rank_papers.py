import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import requests

import rank_papers as ranking


class RankingChecks(unittest.TestCase):
    def setUp(self):
        self.profile = ranking.read_json(ranking.ROOT / "reading_profile.json")
        self.paper = {"id": "2612.11702v1", "title": "A paper", "summary": "Abstract"}
        self.record = {
            "id": self.paper["id"], "topics": ["world-model"],
            "organization": "Tencent / University", "organization_kind": "company",
            "affiliation_verified": True, "affiliation_source": "https://arxiv.org/html/2612.11702v1",
            "affiliation_quote": "Tencent IEG; Tsinghua University",
            "contribution": "A contribution", "why_read": "A reason", "limitation": "Check evidence",
            "read_focus": "Methods", "deep_read": True, "evidence_level": "abstract",
        }

    def validate(self, records, papers=None, profile=None):
        return ranking.validate_ranking({"summary": "Summary", "papers": records}, papers or [self.paper], profile or self.profile)

    def test_invented_paper_is_rejected(self):
        self.record["id"] = "2612.99999v1"
        with self.assertRaisesRegex(ValueError, "Unknown or ambiguous"):
            self.validate([self.record])

    def test_unversioned_model_id_resolves_to_the_archived_version(self):
        self.record["id"] = "2612.11702"
        checked = self.validate([self.record])["papers"][0]
        self.assertEqual(checked["id"], "2612.11702v1")
        self.assertEqual(checked["abstract_url"], "https://arxiv.org/abs/2612.11702v1")

    def test_a_different_explicit_version_is_not_silently_substituted(self):
        self.record["id"] = "2612.11702v2"
        with self.assertRaisesRegex(ValueError, "Unknown or ambiguous"):
            self.validate([self.record])

    def test_an_unversioned_id_cannot_choose_between_multiple_input_versions(self):
        self.record["id"] = "2612.11702"
        papers = [self.paper, {**self.paper, "id": "2612.11702v2"}]
        with self.assertRaisesRegex(ValueError, "Unknown or ambiguous"):
            self.validate([self.record], papers)

    def test_same_paper_cannot_reappear_as_another_version(self):
        second = {**self.paper, "id": "2612.11702v2"}
        record = {**self.record, "id": second["id"]}
        with self.assertRaisesRegex(ValueError, "Unknown or duplicate"):
            self.validate([self.record, record], [self.paper, second])

    def test_company_badge_requires_verified_author_evidence(self):
        record = {**self.record, "affiliation_verified": False, "organization_kind": "unknown"}
        result = self.validate([record])
        self.assertEqual(result["papers"][0]["priority_companies"], [])
        record["organization_kind"] = "company"
        with self.assertRaisesRegex(ValueError, "Unverified"):
            self.validate([record])

    def test_untrusted_link_is_rejected(self):
        self.record["affiliation_source"] = "javascript:alert(1)"
        with self.assertRaisesRegex(ValueError, "source and evidence"):
            self.validate([self.record])

    def test_topic_and_daily_reading_budget_are_enforced(self):
        self.record["topics"] = ["unrelated"]
        with self.assertRaisesRegex(ValueError, "topic"):
            self.validate([self.record])
        self.record["topics"] = ["world-model"]
        papers, records = [], []
        for i in range(6):
            identifier = f"2612.{12000+i}v1"
            papers.append({**self.paper, "id": identifier})
            records.append({**self.record, "id": identifier})
        with self.assertRaisesRegex(ValueError, "Too many deep"):
            self.validate(records, papers)

    def test_priority_companies_sort_first_without_removing_other_work(self):
        academic_paper = {**self.paper, "id": "2612.12001v1"}
        academic = {**self.record, "id": academic_paper["id"], "organization_kind": "academic", "affiliation_quote": "Stanford University"}
        result = self.validate([academic, self.record], [self.paper, academic_paper])
        self.assertEqual([p["id"] for p in result["papers"]], [self.paper["id"], academic_paper["id"]])
        strict = {**self.profile, "organization_mode": "only"}
        with self.assertRaisesRegex(ValueError, "Company-only"):
            self.validate([academic], [academic_paper], strict)

    def test_loading_deduplicates_numerically_by_version(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "papers.json"
            ranking.write_json(path, [{**self.paper, "id": "http://arxiv.org/abs/2612.11702v2"}, {**self.paper, "id": "https://arxiv.org/abs/2612.11702v10"}])
            loaded = ranking.load_papers(path)
            self.assertEqual([p["id"] for p in loaded], ["2612.11702v10"])

    def test_company_aliases_have_word_boundaries(self):
        self.assertEqual(ranking.matching_companies("metaverse and pineapple", self.profile), [])
        self.assertEqual(ranking.matching_companies("KlingAI Research", self.profile), ["Kuaishou / Kling"])

    def test_report_cannot_break_out_of_embedded_json(self):
        template = (ranking.ROOT / "reading_template.html").read_text()
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "reading_template.html").write_text(template)
            ranking.write_json(root / "paper_json/2026-12-07.json", [self.paper])
            ranking.write_json(root / "reports/2026-12-07.json", {
                "date": "2026-12-07", "source_count": 1,
                "summary": "</script><script>alert(1)</script>", "papers": [self.record],
            })
            with patch.object(ranking, "ROOT", root):
                ranking.render_report(root / "reports", root / "reading.html", self.profile)
            rendered = (root / "reading.html").read_text()
            self.assertNotIn("</script><script>alert(1)", rendered)
            payload = rendered.split('<script id="report-data" type="application/json">', 1)[1].split("</script>", 1)[0]
            self.assertEqual(json.loads(payload)["reports"][0]["summary"], "</script><script>alert(1)</script>")

    def test_pilot_reports_match_real_archive_and_budget(self):
        for path in sorted((ranking.ROOT / "reading_rankings").glob("????-??-??.json")):
            report = ranking.read_json(path)
            source = ranking.load_papers(ranking.ROOT / "paper_json" / path.name)
            checked = self.validate(report["papers"], source)
            self.assertLessEqual(sum(p["deep_read"] for p in checked["papers"]), 5)
            self.assertEqual(report["source_count"], len(source))

    def test_history_excludes_future_reports_and_normalizes_versions(self):
        with tempfile.TemporaryDirectory() as temp:
            ranking.write_json(Path(temp) / "2026-12-01.json", {"papers": [{"id": "2611.41909v1"}]})
            ranking.write_json(Path(temp) / "2026-12-08.json", {"papers": [{"id": "2612.11702v1"}]})
            self.assertEqual(ranking.previous_recommendations(temp, "2026-12-07"), {"2611.41909"})

    def test_api_completion_extracts_only_final_text_and_logs_usage(self):
        response = Mock(ok=True)
        response.json.return_value = {
            "status": "completed", "usage": {"input_tokens": 10, "output_tokens": 5},
            "output": [{"type": "web_search_call"}, {"type": "message", "content": [{"type": "output_text", "text": '{"papers": []}'}]}],
        }
        with patch.dict("os.environ", {"OPENAI_API_KEY": "test-only-key"}), patch.object(ranking.requests, "post", return_value=response) as post:
            result, usage = ranking.api_response("Input", ranking.ranking_schema(self.profile), "test-model", search=True)
        self.assertEqual(result, {"papers": []})
        self.assertEqual(usage["input_tokens"], 10)
        self.assertFalse(post.call_args.kwargs["json"]["store"])
        self.assertEqual(post.call_args.kwargs["json"]["tools"], [{"type": "web_search"}])

    def test_timeout_is_not_retried_or_silently_converted_to_a_ranking(self):
        with patch.dict("os.environ", {"OPENAI_API_KEY": "test-only-key"}), patch.object(ranking.requests, "post", side_effect=requests.Timeout) as post:
            with self.assertRaisesRegex(RuntimeError, "no automatic retry"):
                ranking.api_response("Input", {}, "test-model")
        self.assertEqual(post.call_count, 1)

    def test_exhausted_credits_fail_without_fabricating_results(self):
        response = Mock(ok=False, status_code=429)
        response.json.return_value = {"error": {"code": "credit_balance_exhausted"}}
        with patch.dict("os.environ", {"OPENAI_API_KEY": "test-only-key"}), patch.object(ranking.requests, "post", return_value=response):
            with self.assertRaisesRegex(RuntimeError, "credit_balance_exhausted"):
                ranking.api_response("Input", {}, "test-model")


if __name__ == "__main__":
    unittest.main()
