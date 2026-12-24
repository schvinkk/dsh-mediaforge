import unittest

from mediaforge.articles import ArticleLibrary, clean_article_text
from mediaforge.storage import Database


class ArticleLibraryTests(unittest.TestCase):
    def setUp(self):
        self.db = Database(":memory:")
        self.library = ArticleLibrary(self.db)

    def test_html_import_strips_scripts_and_preserves_text(self):
        result = self.library.import_articles([{
            "title": "AI 观察",
            "source_url": "https://example.org/post",
            "platform": "wechat",
            "content": "<article><h1>AI 大模型</h1><p>Agent 工具正在改变工作流程。</p><script>secret()</script></article>",
        }])
        self.assertEqual(result["inserted"], 1)
        article = self.db.list_creator_articles()[0]
        self.assertEqual(article["title"], "AI 观察")
        self.assertEqual(article["platform"], "wechat")
        self.assertGreater(article["character_count"], 0)
        self.assertNotIn("secret", clean_article_text(
            "<div>safe<script>secret</script></div>"))

    def test_duplicate_content_is_not_imported_twice(self):
        article = {"title": "one", "content": "相同的文章内容"}
        first = self.library.import_articles([article])
        second = self.library.import_articles([{"title": "two", "content": "相同的文章内容"}])
        self.assertEqual(first["inserted"], 1)
        self.assertEqual(second["inserted"], 0)
        self.assertEqual(second["duplicates"], 1)

    def test_invalid_source_url_is_rejected(self):
        with self.assertRaises(ValueError):
            self.library.import_articles([{
                "title": "bad", "content": "text", "source_url": "file:///etc/passwd"
            }])

    def test_analysis_reports_sample_and_text_metrics(self):
        self.library.import_articles([
            {"title": "one", "content": "AI 大模型与 Agent 工具。\n\n第二段内容！"}
        ])
        result = self.library.analyze()
        self.assertEqual(result["sample_count"], 1)
        self.assertGreater(result["total_characters"], 0)
        self.assertIn("frequent_terms", result)
        self.assertIn("notice", result)


if __name__ == "__main__":
    unittest.main()
