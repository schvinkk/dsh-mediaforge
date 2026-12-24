import unittest

from mediaforge.renderers import render_wechat_html


class WeChatHTMLRendererTests(unittest.TestCase):
    def test_renders_common_markdown_blocks(self):
        result = render_wechat_html(
            "# Heading\n\nA **bold** paragraph with [source](https://example.org/a).\n\n- First\n- Second",
            "Article title",
        )
        self.assertIn("<h1", result)
        self.assertIn("<strong>bold</strong>", result)
        self.assertIn('href="https://example.org/a"', result)
        self.assertIn("<ul", result)
        self.assertIn("Article title", result)

    def test_escapes_raw_html_and_rejects_javascript_links(self):
        result = render_wechat_html(
            '<script>alert("x")</script> [bad](javascript:alert(1))'
        )
        self.assertIn("&lt;script&gt;", result)
        self.assertNotIn("<script>", result)
        self.assertNotIn('href="javascript:', result)

    def test_title_is_not_duplicated_when_body_starts_with_same_heading(self):
        result = render_wechat_html("# Same title\\n\\nBody", "Same title")
        self.assertEqual(result.count("<h1"), 1)

    def test_renders_code_fences_as_escaped_text(self):
        fence = chr(96) * 3
        result = render_wechat_html(fence + "\n<b>not html</b>\n" + fence)
        self.assertIn("&lt;b&gt;not html&lt;/b&gt;", result)
        self.assertNotIn("<b>not html</b>", result)


if __name__ == "__main__":
    unittest.main()
