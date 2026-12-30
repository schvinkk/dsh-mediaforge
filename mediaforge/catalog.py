"""Curated starter RSS/Atom source templates for the MediaForge radar.

All URLs in this list were reachable and returned RSS/Atom XML when this catalog
was verified (2026-12-30). Users subscribe with one click from 热点雷达; templates
are only suggestions and are never fetched automatically.
"""
from __future__ import annotations

SOURCE_TEMPLATES: list[dict[str, str]] = [
    # 科技与商业
    {"id": "tmtpost", "name": "钛媒体", "url": "https://www.tmtpost.com/rss.xml", "category": "科技与商业", "desc": "科技产业、公司与商业模式解读"},
    {"id": "geekpark", "name": "极客公园", "url": "https://www.geekpark.net/rss", "category": "科技与商业", "desc": "科技产品、创业与数字生活"},
    {"id": "huxiu", "name": "虎嗅", "url": "https://www.huxiu.com/rss/0.xml", "category": "科技与商业", "desc": "商业科技评论与趋势"},
    {"id": "ifanr", "name": "爱范儿", "url": "https://www.ifanr.com/feed", "category": "科技与商业", "desc": "消费科技与新品"},
    {"id": "ithome", "name": "IT之家", "url": "https://www.ithome.com/rss/", "category": "科技与商业", "desc": "科技行业快讯"},
    {"id": "solidot", "name": "Solidot 奇客", "url": "https://www.solidot.org/index.rss", "category": "科技与商业", "desc": "科技新闻聚合与趣闻"},
    # 产品与创作
    {"id": "sspai", "name": "少数派", "url": "https://sspai.com/feed", "category": "产品与创作", "desc": "效率工具、数字生活与创作"},
    {"id": "woshipm", "name": "人人都是产品经理", "url": "https://www.woshipm.com/feed", "category": "产品与创作", "desc": "产品方法、运营与用户研究"},
    {"id": "oschina", "name": "开源中国", "url": "https://www.oschina.net/news/rss", "category": "产品与创作", "desc": "开源与软件开发资讯"},
    {"id": "juejin", "name": "掘金", "url": "https://juejin.cn/rss", "category": "产品与创作", "desc": "开发者社区技术文章"},
    {"id": "infoq", "name": "InfoQ", "url": "https://feed.infoq.com/", "category": "产品与创作", "desc": "软件架构与工程技术"},
    # 开发与技术
    {"id": "ruanyifeng", "name": "阮一峰的网络日志", "url": "https://www.ruanyifeng.com/blog/atom.xml", "category": "开发与技术", "desc": "每周科技动态与编程随笔"},
    {"id": "hnrss", "name": "Hacker News", "url": "https://hnrss.org/frontpage", "category": "开发与技术", "desc": "黑客新闻首页热帖"},
    {"id": "githubblog", "name": "GitHub Blog", "url": "https://github.blog/feed/", "category": "开发与技术", "desc": "GitHub 官方产品与工程博客"},
    {"id": "csstricks", "name": "CSS-Tricks", "url": "https://css-tricks.com/feed/", "category": "开发与技术", "desc": "前端与 CSS 实践"},
    {"id": "smashing", "name": "Smashing Magazine", "url": "https://www.smashingmagazine.com/feed/", "category": "开发与技术", "desc": "Web 设计与前端"},
    # 国际视野
    {"id": "techcrunch", "name": "TechCrunch", "url": "https://techcrunch.com/feed/", "category": "国际视野", "desc": "全球科技创业与投资"},
    {"id": "theverge", "name": "The Verge", "url": "https://www.theverge.com/rss/index.xml", "category": "国际视野", "desc": "全球科技与数码"},
    {"id": "wired", "name": "WIRED", "url": "https://www.wired.com/feed/rss", "category": "国际视野", "desc": "科技、商业与文化"},
    {"id": "mittr", "name": "MIT Technology Review", "url": "https://www.technologyreview.com/feed/", "category": "国际视野", "desc": "MIT 科技评论"},
    {"id": "ars", "name": "Ars Technica", "url": "https://feeds.arstechnica.com/arstechnica/index", "category": "国际视野", "desc": "深度科技分析与评论"},
    {"id": "sciencedaily", "name": "ScienceDaily", "url": "https://www.sciencedaily.com/rss/top/science.xml", "category": "国际视野", "desc": "科学研究进展"},
    # 财经与职场
    {"id": "marketwatch", "name": "MarketWatch", "url": "https://feeds.content.dowjones.io/public/rss/mw_topstories", "category": "财经与职场", "desc": "全球市场与商业头条"},
    {"id": "cnbc_business", "name": "CNBC Business", "url": "https://www.cnbc.com/id/10001147/device/rss/rss.html", "category": "财经与职场", "desc": "商业、公司与宏观经济"},
    {"id": "fortune", "name": "Fortune", "url": "https://fortune.com/feed/", "category": "财经与职场", "desc": "商业趋势、领导力与职场"},
    {"id": "fastcompany", "name": "Fast Company", "url": "https://www.fastcompany.com/rss", "category": "财经与职场", "desc": "创新、设计、职场与创业"},
    # 教育与健康
    {"id": "insidehighered", "name": "Inside Higher Ed", "url": "https://www.insidehighered.com/rss.xml", "category": "教育与健康", "desc": "高等教育新闻与观点"},
    {"id": "neurosciencenews", "name": "Neuroscience News", "url": "https://neurosciencenews.com/feed/", "category": "教育与健康", "desc": "脑科学、学习与心理学研究"},
    {"id": "npr_health", "name": "NPR Health", "url": "https://feeds.npr.org/1128/rss.xml", "category": "教育与健康", "desc": "公共健康与医学科普"},
    {"id": "who", "name": "WHO News", "url": "https://www.who.int/rss-feeds/news-english.xml", "category": "教育与健康", "desc": "世界卫生组织官方新闻"},
    {"id": "nature", "name": "Nature", "url": "https://www.nature.com/nature.rss", "category": "教育与健康", "desc": "自然科研要闻与论文亮点"},
    # 生活方式与亲子
    {"id": "thekitchn", "name": "The Kitchn", "url": "https://www.thekitchn.com/main.rss", "category": "生活方式与亲子", "desc": "家常料理、厨房与饮食灵感"},
    {"id": "bonappetit", "name": "Bon Appétit", "url": "https://www.bonappetit.com/feed/rss", "category": "生活方式与亲子", "desc": "美食文化、食谱与探店"},
    {"id": "nomadicmatt", "name": "Nomadic Matt", "url": "https://www.nomadicmatt.com/travel-blog/feed/", "category": "生活方式与亲子", "desc": "旅行攻略与目的地见闻"},
    {"id": "tinybuddha", "name": "Tiny Buddha", "url": "https://tinybuddha.com/feed/", "category": "生活方式与亲子", "desc": "情绪成长与生活感悟"},
    {"id": "fatherly", "name": "Fatherly", "url": "https://www.fatherly.com/rss", "category": "生活方式与亲子", "desc": "育儿、亲子关系与家庭生活"},
    {"id": "motherly", "name": "Motherly", "url": "https://mother.ly/feed/", "category": "生活方式与亲子", "desc": "妈妈视角的育儿与生活"},
    {"id": "artofmanliness", "name": "The Art of Manliness", "url": "https://www.artofmanliness.com/feed/", "category": "生活方式与亲子", "desc": "自我成长、习惯与生活技能"},
    # 影视娱乐与体育
    {"id": "variety", "name": "Variety", "url": "https://variety.com/feed/", "category": "影视娱乐与体育", "desc": "影视产业、票房与娱乐商业"},
    {"id": "hollywoodreporter", "name": "The Hollywood Reporter", "url": "https://www.hollywoodreporter.com/feed/", "category": "影视娱乐与体育", "desc": "好莱坞影视与评论"},
    {"id": "indiewire", "name": "IndieWire", "url": "https://www.indiewire.com/feed/", "category": "影视娱乐与体育", "desc": "电影、剧集与独立影像"},
    {"id": "espn", "name": "ESPN", "url": "https://www.espn.com/espn/rss/news", "category": "影视娱乐与体育", "desc": "体育赛事与热点"},
    # 设计·数码·汽车
    {"id": "dezeen", "name": "Dezeen", "url": "https://www.dezeen.com/feed/", "category": "设计·数码·汽车", "desc": "建筑与设计"},
    {"id": "designboom", "name": "designboom", "url": "https://www.designboom.com/feed/", "category": "设计·数码·汽车", "desc": "工业设计与创意"},
    {"id": "9to5mac", "name": "9to5Mac", "url": "https://9to5mac.com/feed/", "category": "设计·数码·汽车", "desc": "苹果生态与消费数码"},
    {"id": "androidcentral", "name": "Android Central", "url": "https://www.androidcentral.com/feeds.xml", "category": "设计·数码·汽车", "desc": "安卓设备与智能硬件评测"},
    {"id": "petapixel", "name": "PetaPixel", "url": "https://petapixel.com/feed/", "category": "设计·数码·汽车", "desc": "摄影技巧、器材与视觉文化"},
    {"id": "dpreview", "name": "DPReview", "url": "https://www.dpreview.com/feed/", "category": "设计·数码·汽车", "desc": "相机评测与摄影资讯"},
    {"id": "electrek", "name": "Electrek", "url": "https://electrek.co/feed/", "category": "设计·数码·汽车", "desc": "电动车、新能源与出行"},
    {"id": "insideevs", "name": "InsideEVs", "url": "https://insideevs.com/rss/articles/all/", "category": "设计·数码·汽车", "desc": "电动汽车与汽车产业"},
    {"id": "motor1", "name": "Motor1", "url": "https://www.motor1.com/rss/news/all/", "category": "设计·数码·汽车", "desc": "新车发布与汽车文化"},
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