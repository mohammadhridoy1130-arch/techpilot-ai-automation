import unittest

import research


class ResearchParsingTests(unittest.TestCase):
    def test_clean_html_removes_tags_and_collapses_whitespace(self):
        self.assertEqual(research.clean_html("<b>AI</b>   tools &amp; apps"), "AI tools &amp; apps")

    def test_feed_parser_keeps_source_and_date_fields(self):
        import xml.etree.ElementTree as ET
        xml = """<rss><channel><item><title>New software feature</title>
        <link>https://example.com/story</link><description>Useful update</description>
        <pubDate>Sun, 06 Dec 2026 08:00:00 GMT</pubDate><source>Example News</source>
        </item></channel></rss>"""
        from unittest.mock import patch, Mock
        response = Mock()
        response.content = xml.encode("utf-8")
        response.raise_for_status.return_value = None
        with patch.object(research.requests, "get", return_value=response):
            items = research.fetch_feed("Useful software", "test query")
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["publisher"], "Example News")
        self.assertEqual(items[0]["url"], "https://example.com/story")
        self.assertTrue(items[0]["published_at_utc"])


if __name__ == "__main__":
    unittest.main()
