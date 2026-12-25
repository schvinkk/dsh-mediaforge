"""Markdown export for saved, source-grounded AI research analyses."""
from __future__ import annotations

from urllib.parse import quote, urlsplit


def _plain(value: object) -> str:
    return str(value or "").replace("\r\n", " ").replace("\r", " ").replace("\n", " ").strip()


def _markdown(value: object) -> str:
    text = _plain(value)
    for char in ("\\", "|", "[", "]", "*", "_", "`", "#"):
        text = text.replace(char, "\\" + char)
    return text


def _source_link(evidence: dict) -> str:
    title = _markdown(evidence.get("title") or evidence.get("source_name") or "来源")
    url = str(evidence.get("url") or "").strip()
    parts = urlsplit(url)
    if (parts.scheme in {"http", "https"} and parts.hostname
            and not parts.username and not parts.password
            and not any(char.isspace() for char in url)):
        safe_url = quote(url, safe=":/?#@!def _markdown(value: object) -> str:
    return _plain(value).replace("\\", "\\\\").replace("|", "\\|")


def _source_link(evidence: dict) -> str:
    title = _markdown(evidence.get("title") or evidence.get("source_name") or "来源")
    url = str(evidence.get("url") or "").strip()
    parts = urlsplit(url)
    if parts.scheme in {"http", "https"} and parts.hostname:
        safe_url = url.replace("(", "%28").replace(")", "%29").replace(" ", "%20")
        return f"[{title}]({safe_url})"
    return title'*+,;=%")
        return f"[{title}]({safe_url})"
    return title


def _quote_block(quote: object) -> list[str]:
    text = str(quote or "").replace("\r\n", "\n").replace("\r", "\n")
    return ["> " + line for line in text.split("\n")]


def research_analysis_to_markdown(record: dict) -> str:
    analysis = record.get("analysis") or {}
    labels = {
        "fact": "事实性主张",
        "opinion": "观点",
        "prediction": "预测",
        "unknown": "待分类",
    }
    assessments = {
        "excerpt_supports_multiple_sources": "多个来源摘要有摘录支持（不代表独立核验）",
        "excerpt_supports_single_source": "单一来源摘要有摘录支持",
        "excerpt_conflict": "来源摘要存在支持与反向冲突",
        "excerpt_contradicts_claim": "来源摘要与主张相反",
        "insufficient_excerpt": "摘要证据不足",
        "opinion_or_uncertain": "观点、预测或不确定主张",
    }
    lines = [
        f"# AI 研究证据分析：{_markdown(analysis.get('title') or '未命名选题')}",
        "",
        f"- 分析记录：#{record.get('id', '')}",
        f"- 选题 ID：{record.get('topic_id', '')}",
        f"- 模型：{_markdown(record.get('model') or '未知')}",
        f"- 分析时间：{_markdown(record.get('created_at') or '未知')}",
        f"- 来源观测：{record.get('source_observation_count', analysis.get('source_observation_count', 0))}",
        f"- 主张数量：{record.get('claim_count', len(analysis.get('claims', [])))}",
        "",
        "> 本报告只整理本地保存的来源标题与 RSS 摘要。摘录逐字匹配不等于事实核验；RSS 摘要可能不完整，来源也可能转载同一上游材料。发布前必须打开原文人工核对。",
        "",
        "## 主张与证据",
        "",
    ]
    claims = analysis.get("claims", [])
    if not isinstance(claims, list) or not claims:
        lines.append("当前没有可展示的主张。")
    else:
        for index, claim in enumerate(claims, 1):
            if not isinstance(claim, dict):
                continue
            claim_type = labels.get(claim.get("claim_type"), "待分类")
            assessment = assessments.get(claim.get("assessment"), _markdown(claim.get("assessment")))
            lines.extend([
                f"### {index}. {_markdown(claim.get('claim'))}",
                "",
                f"- 类型：{claim_type}",
                f"- 摘录判断：{assessment}",
                f"- 置信度：{_markdown(claim.get('confidence') or 'low')}",
                "- 需要人工核验：是",
            ])
            for field, heading in (
                ("supporting_evidence", "支持性摘录"),
                ("contradicting_evidence", "反向摘录"),
            ):
                evidence_rows = claim.get(field, [])
                if not isinstance(evidence_rows, list) or not evidence_rows:
                    continue
                lines.extend(["", f"**{heading}**", ""])
                for evidence in evidence_rows:
                    if not isinstance(evidence, dict):
                        continue
                    lines.extend(_quote_block(evidence.get("quote")))
                    lines.append("")
                    lines.append(
                        f"来源：{_source_link(evidence)}"
                        + (f" · 发布时间：{_markdown(evidence.get('published_at'))}"
                           if evidence.get("published_at") else "")
                    )
                    lines.append("")
            if claim.get("caveat"):
                lines.extend([f"限制条件：{_markdown(claim['caveat'])}", ""])
            lines.append("---")
            lines.append("")

    for field, heading in (
        ("unresolved_questions", "待确认问题"),
        ("follow_up_checks", "后续核查事项"),
        ("limitations", "分析限制"),
    ):
        values = analysis.get(field, [])
        if not isinstance(values, list) or not values:
            continue
        lines.extend([f"## {heading}", ""])
        lines.extend(f"- {_markdown(value)}" for value in values)
        lines.append("")

    if analysis.get("notice"):
        lines.extend(["## 说明", "", _markdown(analysis["notice"]), ""])
    lines.extend(["---", "DSH MediaForge · Local Research Analysis", ""])
    return "\n".join(lines)
