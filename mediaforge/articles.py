"""Local import and transparent heuristic analysis of creator-owned articles."""
from __future__ import annotations

import hashlib
import html
import re
from collections import Counter
from datetime import datetime, timezone
from html.parser import HTMLParser
from statistics import median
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
CTA_MARKERS = ("欢迎留言", "评论区", "告诉我", "你怎么看", "欢迎讨论",
               "记得关注", "点个关注", "点赞", "收藏", "转发", "分享给")
QUESTION_OPENERS = ("为什么", "如何", "怎么", "你是否", "有没有", "什么是", "是否")


def _distribution(values: list[int]) -> dict:
    if not values:
        return {"count": 0, "min": 0, "median": 0, "average": 0, "max": 0}
    return {
        "count": len(values),
        "min": min(values),
        "median": round(median(values), 1),
        "average": round(sum(values) / len(values), 1),
        "max": max(values),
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
            self.parts.append("\\n")

    def handle_endtag(self, tag):
        if tag.lower() in {"script", "style", "noscript"} and self.skip_depth:
            self.skip_depth -= 1
        elif tag.lower() in {"p", "div", "li", "h1", "h2", "h3", "tr"}:
            self.parts.append("\\n")

    def handle_data(self, data):
        if not self.skip_depth:
            self.parts.append(data)


def clean_article_text(content: str) -> str:
    if not isinstance(content, str):
        raise ValueError("Article content must be text")
    if re.search(r"<\\s*(?:html|body|article|div|p|h[1-6]|section)\\b", content, re.I):
        parser = _TextExtractor()
        parser.feed(content)
        text = "".join(parser.parts)
    else:
        text = html.unescape(content)
    text = re.sub(r"\\x60\\x60\\x60.*?\\x60\\x60\\x60", " ", text, flags=re.S)
    text = re.sub(r"!\\[[^\\]]*\\]\\([^)]+\\)", " ", text)
    text = re.sub(r"\\[([^\\]]+)\\]\\([^)]+\\)", r"\\1", text)
    text = re.sub(r"^\\s{0,3}#{1,6}\\s*", "", text, flags=re.M)
    text = re.sub(r"[\\x60*_>~]", " ", text)
    text = re.sub(r"[ \\t]+", " ", text)
    text = re.sub(r"\\n{3,}", "\\n\\n", text)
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
            return {"sample_count": 0, "notice": "尚未导入历史文章。",
                    "style_signature": {"sample_count": 0, "notice": "没有可分析的文章样本。"}}

        texts = [row["content_text"] for row in articles]
        combined = "\\n".join(texts)
        article_lengths = [len(text) for text in texts]
        all_paragraphs: list[str] = []
        all_sentences: list[str] = []
        paragraphs_per_article: list[int] = []
        list_like_paragraphs = 0
        heading_like_paragraphs = 0
        cta_ending_articles = 0
        question_opening_articles = 0
        platform_counts: Counter[str] = Counter()

        for article, text in zip(articles, texts):
            row_paragraphs = [p.strip() for p in re.split(r"\\n\\s*\\n+", text) if p.strip()]
            if not row_paragraphs and text.strip():
                row_paragraphs = [text.strip()]
            paragraphs_per_article.append(len(row_paragraphs))
            all_paragraphs.extend(row_paragraphs)
            all_sentences.extend(
                sentence.strip()
                for sentence in re.split(r"[。！？!?；;]+|\\n+", text)
                if sentence.strip()
            )
            list_like_paragraphs += sum(
                bool(re.match(r"^(?:[-•·]|\\d{1,2}[、.)）])\\s*", p))
                for p in row_paragraphs
            )
            heading_like_paragraphs += sum(
                2 <= len(p) <= 30 and not re.search(r"[。！？!?；;]$", p)
                for p in row_paragraphs
            )
            tail = row_paragraphs[-1] if row_paragraphs else ""
            if any(marker in tail for marker in CTA_MARKERS):
                cta_ending_articles += 1
            opening = text.lstrip()[:120]
            if opening.startswith(QUESTION_OPENERS) or re.search(r"[？?]", opening[:80]):
                question_opening_articles += 1
            platform = str(article.get("platform") or "").strip()
            if platform:
                platform_counts[platform] += 1

        zh_runs = re.findall(r"[\\u4e00-\\u9fff]{2,}", combined)
        terms = Counter()
        for run in zh_runs:
            for i in range(len(run) - 1):
                term = run[i:i + 2]
                if term not in STOPWORDS_ZH:
                    terms[term] += 1
        english = re.findall(r"\\b[a-zA-Z][a-zA-Z0-9_-]{2,}\\b", combined.casefold())
        terms.update(word for word in english if word not in {
            "the", "and", "for", "with", "that", "this", "are", "you"
        })

        total_chars = sum(article_lengths)
        paragraphs = [p for p in all_paragraphs if p]
        sentences = [s for s in all_sentences if s]
        first_person = len(re.findall(r"我们|我", combined))
        second_person = len(re.findall(r"你们|你", combined))
        question_marks = combined.count("?") + combined.count("？")
        exclamation_marks = combined.count("!") + combined.count("！")
        colons = combined.count(":") + combined.count("：")
        per_thousand = lambda value: round(value * 1000 / max(1, total_chars), 2)

        style_signature = {
            "sample_count": len(articles),
            "article_characters": _distribution(article_lengths),
            "paragraph_characters": _distribution([len(p) for p in paragraphs]),
            "sentence_characters": _distribution([len(s) for s in sentences]),
            "structure": {
                "average_paragraphs_per_article": round(
                    sum(paragraphs_per_article) / max(1, len(paragraphs_per_article)), 1
                ),
                "list_like_paragraphs": list_like_paragraphs,
                "heading_like_paragraphs": heading_like_paragraphs,
                "long_paragraph_share_percent": round(
                    100 * sum(len(p) >= 300 for p in paragraphs) / max(1, len(paragraphs)), 1
                ),
                "short_paragraph_share_percent": round(
                    100 * sum(len(p) <= 40 for p in paragraphs) / max(1, len(paragraphs)), 1
                ),
            },
            "voice": {
                "first_person_mentions_per_1000_chars": per_thousand(first_person),
                "second_person_mentions_per_1000_chars": per_thousand(second_person),
            },
            "engagement": {
                "question_marks_per_1000_chars": per_thousand(question_marks),
                "exclamation_marks_per_1000_chars": per_thousand(exclamation_marks),
                "question_opening_articles": question_opening_articles,
                "cta_ending_articles": cta_ending_articles,
                "cta_ending_share_percent": round(
                    100 * cta_ending_articles / max(1, len(articles)), 1
                ),
            },
            "platform_distribution": dict(sorted(platform_counts.items())),
            "notice": "这是可复算的文本结构统计，不等同于语义画像、读者画像或对写作质量的判断；样本可能不完整，需人工确认。",
        }

        return {
            "sample_count": len(articles),
            "total_characters": total_chars,
            "average_article_characters": round(total_chars / len(articles)),
            "average_paragraph_characters": round(
                sum(map(len, paragraphs)) / max(1, len(paragraphs))
            ),
            "average_sentence_characters": round(
                sum(map(len, sentences)) / max(1, len(sentences))
            ),
            "paragraph_count": len(paragraphs),
            "punctuation": {
                "question_marks": question_marks,
                "exclamation_marks": exclamation_marks,
                "colons": colons,
            },
            "frequent_terms": [
                {"term": term, "count": count} for term, count in terms.most_common(20)
            ],
            "style_signature": style_signature,
            "analyzed_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
            "notice": "本地文章结构与词频统计；不推断作者身份或读者人口属性，不会自动修改账号画像。",
        }
