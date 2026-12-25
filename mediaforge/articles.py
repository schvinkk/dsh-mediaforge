"""Local import and transparent heuristic analysis of creator-owned articles."""
from __future__ import annotations

import hashlib
import html
import re
from collections import Counter
from datetime import datetime, timezone
from html.parser import HTMLParser
from urllib.parse import urlsplit

from .storage import Database

MAX_ARTICLES_PER_IMPORT = 20
MAX_ARTICLE_CHARS = 300_000
MAX_IMPORT_CHARS = 1_000_000
STOPWORDS_ZH = {
    "我们", "你们", "他们", "她们", "这个", "那个", "这些", "那些", "以及",
    "但是", "因为", "所以", "如果", "可以", "一个", "没有", "什么", "怎么",
    "就是", "进行", "通过", "对于", "非常", "更多", "自己", "大家", "今天",
    "现在", "已经", "还有", "不是", "可能", "作为", "其中", "这种", "这样",
}


class _TextExtractor(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.skip_depth = 0

    def handle_starttag(self, tag, attrs):
        if tag.lower() in {"script", "style", "noscript"}:
            self.skip_depth += 1
        elif tag.lower() in {"p", "div", "br", "li", "h1", "h2", "h3", "tr"}:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag.lower() in {"script", "style", "noscript"} and self.skip_depth:
            self.skip_depth -= 1
        elif tag.lower() in {"p", "div", "li", "h1", "h2", "h3", "tr"}:
            self.parts.append("\n")

    def handle_data(self, data):
        if not self.skip_depth:
            self.parts.append(data)


def clean_article_text(content: str) -> str:
    if not isinstance(content, str):
        raise ValueError("Article content must be text")
    if re.search(r"<\s*(?:html|body|article|div|p|h[1-6]|section)\b", content, re.I):
        parser = _TextExtractor()
        parser.feed(content)
        text = "".join(parser.parts)
    else:
        text = html.unescape(content)
    text = re.sub(r"\x60\x60\x60.*?\x60\x60\x60", " ", text, flags=re.S)
    text = re.sub(r"!\[[^\]]*\]\([^)]+\)", " ", text)
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    text = re.sub(r"^\s{0,3}#{1,6}\s*", "", text, flags=re.M)
    text = re.sub(r"[\x60*_>~]", " ", text)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _validate_source_url(value: str) -> str:
    if not value:
        return ""
    parts = urlsplit(value)
    if parts.scheme not in {"http", "https"} or not parts.hostname or parts.username or parts.password:
        raise ValueError("Article source_url must be an absolute HTTP(S) URL without credentials")
    return value[:2048]


class ArticleLibrary:
    def __init__(self, database: Database):
        self.db = database

    def import_articles(self, articles: list[dict]) -> dict:
        if not isinstance(articles, list) or not articles or len(articles) > MAX_ARTICLES_PER_IMPORT:
            raise ValueError(f"Provide between 1 and {MAX_ARTICLES_PER_IMPORT} articles")
        prepared = []
        total_chars = 0
        for raw in articles:
            if not isinstance(raw, dict):
                raise ValueError("Each article must be an object")
            title = str(raw.get("title", "")).strip()[:300]
            content = raw.get("content")
            if content is None:
                content = raw.get("content_text", "")
            text = clean_article_text(content)
            if not title or not text:
                raise ValueError("Each article needs a title and non-empty content")
            if len(text) > MAX_ARTICLE_CHARS:
                raise ValueError("An article exceeds the 300,000 character limit")
            total_chars += len(text)
            if total_chars > MAX_IMPORT_CHARS:
                raise ValueError("An import batch exceeds the 1,000,000 character limit")
            digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
            prepared.append({
                "title": title,
                "source_url": _validate_source_url(str(raw.get("source_url", "")).strip()),
                "platform": str(raw.get("platform", "")).strip()[:50],
                "content_text": text,
                "content_hash": digest,
                "character_count": len(text),
            })
        inserted = self.db.save_creator_articles(prepared)
        return {"received": len(prepared), "inserted": inserted,
                "duplicates": len(prepared) - inserted,
                "analysis": self.analyze()}

    def analyze(self) -> dict:
        articles = self.db.get_creator_article_texts(100)
        if not articles:
            return {"sample_count": 0, "notice": "尚未导入历史文章。"}
        texts = [row["content_text"] for row in articles]
        combined = "\n".join(texts)
        paragraphs = [p.strip() for p in re.split(r"\n\s*\n", combined) if p.strip()]
        sentences = [s.strip() for s in re.split(r"[。！？!?；;]+", combined) if s.strip()]
        zh_runs = re.findall(r"[\u4e00-\u9fff]{2,}", combined)
        terms = Counter()
        for run in zh_runs:
            for i in range(len(run) - 1):
                term = run[i:i + 2]
                if term not in STOPWORDS_ZH:
                    terms[term] += 1
        english = re.findall(r"\b[a-zA-Z][a-zA-Z0-9_-]{2,}\b", combined.casefold())
        terms.update(word for word in english if word not in {"the", "and", "for", "with", "that", "this", "are", "you"})
        total_chars = sum(row["character_count"] for row in articles)
        return {
            "sample_count": len(articles),
            "total_characters": total_chars,
            "average_article_characters": round(total_chars / len(articles)),
            "average_paragraph_characters": round(sum(map(len, paragraphs)) / max(1, len(paragraphs))),
            "average_sentence_characters": round(sum(map(len, sentences)) / max(1, len(sentences))),
            "paragraph_count": len(paragraphs),
            "punctuation": {
                "question_marks": combined.count("?") + combined.count("？"),
                "exclamation_marks": combined.count("!") + combined.count("！"),
                "colons": combined.count(":") + combined.count("："),
            },
            "frequent_terms": [{"term": term, "count": count}
                               for term, count in terms.most_common(20)],
            "analyzed_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
            "notice": "仅为本地文本统计与词频线索，不代表语义理解、读者画像或 AI 风格结论；请人工确认。",
        }
