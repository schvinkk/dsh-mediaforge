import unittest

from mediaforge.research_export import research_analysis_to_markdown


class ResearchExportTests(unittest.TestCase):
    def test_report_escapes_untrusted_markdown_and_only_links_http_sources(self):
        record = {
            "id": 4,
            "topic_id": 9,
            "model": "test-model",
            "created_at": "2026-12-26T00:00:00Z",
            "source_observation_count": 2,
            "claim_count": 1,
            "analysis": {
                "title": "<script>alert(1)</script> Research",
                "claims": [{
                    "claim": "**Untrusted claim**",
                    "claim_type": "fact",
                    "assessment": "excerpt_supports_single_source",
                    "confidence": "low",
                    "supporting_evidence": [
                        {
                            "quote": "<img src=x onerror=alert(1)> *quoted text*",
                            "title": "[Source] **Title**",
                            "url": "https://example.org/article(1).html",
                            "source_name": "Example",
                            "published_at": "2026-12-20",
                        },
                    ],
                    "contradicting_evidence": [
                        {
                            "quote": "Untrusted URL must remain plain text.",
                            "title": "Unsafe",
                            "url": "javascript:alert(1)",
                            "source_name": "Unsafe",
                        }
                    ],
                    "caveat": "Check **context**.",
                }],
                "unresolved_questions": ["<script>unknown</script>"],
                "follow_up_checks": [],
                "limitations": [],
                "notice": "Manual review required.",
            },
        }
        markdown = research_analysis_to_markdown(record)
        self.assertNotIn("<script>", markdown)
        self.assertNotIn("<img", markdown)
        self.assertIn("&lt;script&gt;", markdown)
        self.assertIn("\\*\\*Untrusted claim\\*\\*", markdown)
        self.assertIn("https://example.org/article%281%29.html", markdown)
        self.assertNotIn("](javascript:", markdown)
        self.assertIn("\\*quoted text\\*", markdown)
        self.assertIn("需要人工核验：是", markdown)


if __name__ == "__main__":
    unittest.main()
