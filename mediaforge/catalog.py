"""Curated starter RSS/Atom source templates for the MediaForge radar.

All URLs are public feeds that were reachable when this list was compiled.
Users can subscribe with one click from the 热点雷达 page; templates are just
suggestions and never fetched automatically.
"""
from __future__ import annotations

SOURCE_TEMPLATES: list[dict[str, str]] = [
    # 科技与商业
    {"id": "36kr", "name": "36氪", "url": "https://36kr.com/feed", "category": "科技与商业", "desc": "创投、公司与商业科技资讯"},
    {"id": "huxiu", "name": "虎嗅", "url": "https://www.huxiu.com/rss/0.xml", "category": "科技与商业", "desc": "商业科技评论与趋势"},
    {"id": "ifanr", "name": "爱范儿", "url": "https://www.ifanr.com/feed", "category": "科技与商业", "desc": "消费科技与新品"},
    {"id": "ithome", "name": "IT之家", "url": "https://www.ithome.com/rss/", "category": "科技与商业", "desc": "科技行业快讯"},
    {"id": "jiqizhixin", "name": "机器之心", "url": "https://www.jiqizhixin.com/rss", "category": "科技与商业", "desc": "人工智能与前沿研究"},
    {"id": "wallstreetcn", "name": "华尔街见闻", "url": "https://wallstreetcn.com/rss.xml", "category": "科技与商业", "desc": "财经与市场资讯"},
    # 产品与创作
    {"id": "sspai", "name": "少数派", "url": "https://sspai.com/feed", "category": "产品与创作", "desc": "效率工具、数字生活与创作"},
    {"id": "solidot", "name": "Solidot 奇客", "url": "https://www.solidot.org/index.rss", "category": "产品与创作", "desc": "科技新闻聚合与趣闻"},
    {"id": "oschina", "name": "开源中国", "url": "https://www.oschina.net/news/rss", "category": "产品与创作", "desc": "开源与软件开发资讯"},
    {"id": "juejin", "name": "掘金", "url": "https://juejin.cn/rss", "category": "产品与创作", "desc": "开发者社区技术文章"},
    # 开发与技术
    {"id": "ruanyifeng", "name": "阮一峰的网络日志", "url": "https://www.ruanyifeng.com/blog/atom.xml", "category": "开发与技术", "desc": "每周科技动态与编程随笔"},
    {"id": "infoq", "name": "InfoQ", "url": "https://feed.infoq.com/", "category": "开发与技术", "desc": "软件架构与工程技术"},
    {"id": "hnrss", "name": "Hacker News", "url": "https://hnrss.org/frontpage", "category": "开发与技术", "desc": "黑客新闻首页热帖"},
    {"id": "githubblog", "name": "GitHub Blog", "url": "https://github.blog/feed/", "category": "开发与技术", "desc": "GitHub 官方产品与工程博客"},
    {"id": "csstricks", "name": "CSS-Tricks", "url": "https://css-tricks.com/feed/", "category": "开发与技术", "desc": "前端与 CSS 实践"},
    {"id": "smashing", "name": "Smashing Magazine", "url": "https://www.smashingmagazine.com/feed/", "category": "开发与技术", "desc": "Web 设计与前端"},
    # 国际视野
    {"id": "theverge", "name": "The Verge", "url": "https://www.theverge.com/rss/index.xml", "category": "国际视野", "desc": "全球科技与数码"},
    {"id": "wired", "name": "WIRED", "url": "https://www.wired.com/feed/rss", "category": "国际视野", "desc": "科技、商业与文化"},
    {"id": "mittr", "name": "MIT Technology Review", "url": "https://www.technologyreview.com/feed/", "category": "国际视野", "desc": "MIT 科技评论"},
    {"id": "sciencedaily", "name": "ScienceDaily", "url": "https://www.sciencedaily.com/rss/top/science.xml", "category": "国际视野", "desc": "科学研究进展"},
    {"id": "dezeen", "name": "Dezeen", "url": "https://www.dezeen.com/feed/", "category": "国际视野", "desc": "建筑与设计"},
    {"id": "designboom", "name": "designboom", "url": "https://www.designboom.com/feed/", "category": "国际视野", "desc": "工业设计与创意"},
]


def list_source_templates() -> dict:
    """Group templates by category, keeping a stable order."""
    categories: list[dict] = []
    index: dict[str, dict] = {}
    for item in SOURCE_TEMPLATES:
        cat = item["category"]
        if cat not in index:
            index[cat] = {"name": cat, "items": []}
            categories.append(index[cat])
        index[cat]["items"].append({k: item[k] for k in ("id", "name", "url", "desc", "category")})
    return {"categories": categories, "count": len(SOURCE_TEMPLATES)}