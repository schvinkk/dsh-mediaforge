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

    def test_style_signature_reports_structure_voice_engagement_and_platforms(self):
        self.library.import_articles([
            {
                "title": "为什么要研究 AI？",
                "platform": "wechat",
                "content": "为什么要研究 AI？我们每天都在使用工具。\n\n你可以从工作流开始。\n\n欢迎留言，告诉我你的看法。",
            },
            {
                "title": "Workflow notes",
                "platform": "douyin",
                "content": "AI 工具实践。\n\n- 第一步：整理资料\n\n- 第二步：验证来源！",
            },
        ])
        result = self.library.analyze()
        signature = result["style_signature"]
        self.assertEqual(signature["sample_count"], 2)
        self.assertEqual(self.library.analyze(limit=1)["sample_count"], 1)
        self.assertEqual(signature["article_characters"]["count"], 2)
        self.assertGreater(signature["paragraph_characters"]["average"], 0)
        self.assertGreater(signature["sentence_characters"]["average"], 0)
        self.assertGreater(signature["voice"]["first_person_mentions_per_1000_chars"], 0)
        self.assertGreater(signature["voice"]["second_person_mentions_per_1000_chars"], 0)
        self.assertEqual(signature["engagement"]["question_opening_articles"], 1)
        self.assertEqual(signature["engagement"]["cta_ending_articles"], 1)
        self.assertEqual(signature["platform_distribution"], {"douyin": 1, "wechat": 1})
        self.assertGreater(signature["structure"]["list_like_paragraphs"], 0)
        self.assertIn("不等同于语义画像", signature["notice"])

    def test_empty_archive_has_empty_style_signature(self):
        result = self.library.analyze()
        self.assertEqual(result["sample_count"], 0)
        self.assertEqual(result["style_signature"]["sample_count"], 0)

    def test_json_export_can_be_imported_without_losing_article_fields(self):
        self.library.import_articles([{
            "title": "Archive article",
            "content": "# 标题\n\n保留正文与段落。",
            "source_url": "https://example.org/archive",
            "platform": "wechat",
        }])
        exported = self.db.export_creator_articles()
        target_db = Database(":memory:")
        target_library = ArticleLibrary(target_db)

        result = target_library.import_articles(exported)
        imported = target_db.export_creator_articles()

        self.assertEqual(result["inserted"], 1)
        self.assertEqual(imported[0]["title"], "Archive article")
        self.assertEqual(imported[0]["content_text"], "标题\n\n保留正文与段落。")
        self.assertEqual(imported[0]["source_url"], "https://example.org/archive")
        self.assertEqual(imported[0]["platform"], "wechat")
        self.assertEqual(target_library.import_articles(exported)["duplicates"], 1)


if __name__ == "__main__":
    unittest.main()
