"""Optional MCP server exposing MediaForge workflows to compatible AI hosts.

Install with: pip install "dsh-mediaforge[mcp]"
Run with: mediaforge-mcp
"""
from __future__ import annotations

import json
import sys
from typing import Any

from . import __version__
from .ai import (
    AIConfig, OpenAICompatibleClient, analyze_creator_profile as analyze_creator_profile_with_ai,
    generate_article_draft, generate_platform_variant as generate_platform_variant_with_ai,
    suggest_draft_titles, compose_draft_text, resolve_ai_config,
)
from .articles import ArticleLibrary
from .briefs import ResearchBriefBuilder
from .config import get_database_path
from .feeds import parse_opml, render_opml
from .ingestion import IngestionService
from .platforms import get_platform_profile, list_platform_profiles
from .renderers import render_wechat_html
from .storage import Database
from .topics import TopicEngine


def create_mcp_server(database: Database | None = None):
    try:
        from mcp.server import MCPServer
    except ImportError as exc:
        raise RuntimeError(
            'MCP support is optional. Install it with: pip install "dsh-mediaforge[mcp]" (Python 3.11+)'
        ) from exc

    db = database or Database(get_database_path())
    service = IngestionService(db)
    server = MCPServer(
        "DSH MediaForge",
        instructions=(
            "Local-first creator research and writing tools. "
            "Never claim that content was published: this server has no publishing tools. "
            "Respect source provenance, verify claims and request user approval before write operations."
        ),
    )

    @server.tool()
    def get_dashboard_summary() -> dict:
        """Read local counts for feeds, collected items, imported articles, topics and drafts."""
        return db.dashboard_summary()

    @server.tool()
    def list_sources() -> dict:
        """List configured RSS/Atom sources and their enabled/sync status."""
        return {"sources": db.list_sources()}

    @server.tool()
    def add_source(name: str, url: str) -> dict:
        """Add a public RSS/Atom source after the user explicitly requests it."""
        return {"source": service.add_source(name, url)}

    @server.tool()
    def import_opml(opml_xml: str) -> dict:
        """Import RSS/Atom subscriptions from user-provided OPML XML."""
        entries = parse_opml(opml_xml)
        added, duplicates, errors = 0, 0, []
        for entry in entries:
            try:
                service.add_source(entry["name"], entry["url"])
                added += 1
            except ValueError as exc:
                if "already exists" in str(exc):
                    duplicates += 1
                else:
                    errors.append(str(exc)[:200])
        return {"discovered": len(entries), "added": added, "duplicates": duplicates, "errors": errors[:20]}

    @server.tool()
    def export_opml() -> str:
        """Export configured feed sources as OPML XML."""
        return render_opml(db.list_sources())

    @server.tool()
    def sync_source(source_id: int) -> dict:
        """Fetch one enabled public RSS/Atom source. This writes feed items to local storage."""
        return service.sync_source(source_id)

    @server.tool()
    def sync_all_sources() -> dict:
        """Fetch all enabled public RSS/Atom sources into the local database."""
        return service.sync_all()

    @server.tool()
    def search_items(query: str, limit: int = 50) -> dict:
        """Search collected feed item titles and summaries."""
        return {"items": db.list_items(limit=limit, query=query)}

    @server.tool()
    def get_creator_profile() -> dict:
        """Read the creator-controlled niche, audience, tone and topic boundaries."""
        return {"profile": db.get_profile()}

    @server.tool()
    def update_creator_profile(niche: str, audience: str, tone: str,
                               keywords: list[str], excluded_keywords: list[str]) -> dict:
        """Update creator profile fields after the user explicitly approves the changes."""
        return {"profile": db.update_profile({
            "niche": niche, "audience": audience, "tone": tone,
            "keywords": keywords, "excluded_keywords": excluded_keywords,
        })}

    @server.tool()
    def import_creator_articles(articles_json: str) -> dict:
        """Import user-provided TXT/Markdown/HTML article objects from a JSON array string."""
        try:
            articles = json.loads(articles_json)
        except json.JSONDecodeError as exc:
            raise ValueError("articles_json must contain a JSON array") from exc
        return ArticleLibrary(db).import_articles(articles)

    @server.tool()
    def analyze_creator_profile() -> dict:
        """Send up to 10 imported article excerpts to the configured AI provider for profile suggestions; does not save them."""
        client = OpenAICompatibleClient(resolve_ai_config())
        articles = db.get_creator_article_texts(10)
        if not articles:
            raise ValueError("Import creator-owned articles before profile analysis")
        return {
            "suggestion": analyze_creator_profile_with_ai(client, articles),
            "notice": "Suggestions are not saved automatically. Review and approve before updating the profile.",
        }

    @server.tool()
    def generate_topics(limit: int = 100) -> dict:
        """Generate explainable topic candidates from collected items and the current profile."""
        result = TopicEngine(db).generate(limit)
        result["topics"] = db.list_topics(limit)
        return result

    @server.tool()
    def list_topics(status: str = "", limit: int = 50) -> dict:
        """List topic candidates; optionally filter by suggested, saved, in_progress, done or dismissed."""
        return {"topics": db.list_topics(limit, status or None)}

    @server.tool()
    def update_topic_status(topic_id: int, status: str) -> dict:
        """Change a topic's editorial status after the user requests it."""
        topic = db.update_topic_status(topic_id, status)
        if topic is None:
            raise ValueError("Topic not found")
        return {"topic": topic}

    @server.tool()
    def get_topic_research_brief(topic_id: int) -> dict:
        """Return source links, evidence status and a pre-publication verification checklist."""
        return ResearchBriefBuilder(db).build(topic_id)

    @server.tool()
    def get_ai_provider_status() -> dict:
        """Check configured model name and credential presence; never returns API keys."""
        config = resolve_ai_config()
        if not config.configured:
            return {"configured": False, "credential_present": bool(config.api_key)}
        return OpenAICompatibleClient(config).status()

    @server.tool()
    def list_platforms() -> dict:
        """List the seven current platform-specific editorial output contracts."""
        return {"platforms": list_platform_profiles()}

    @server.tool()
    def generate_draft(topic_id: int, instruction: str = "") -> dict:
        """Generate and save a local AI article draft from a research brief. Does not publish."""
        client = OpenAICompatibleClient(resolve_ai_config())
        brief = ResearchBriefBuilder(db).build(topic_id)
        body = generate_article_draft(client, brief, instruction)
        first_line = next((line.strip() for line in body.splitlines() if line.strip()), "Untitled draft")
        title = first_line.lstrip("# ").strip()[:300]
        return {"draft": db.save_draft(topic_id, title, body, client.config.model)}

    @server.tool()
    def list_drafts() -> dict:
        """List saved draft metadata."""
        return {"drafts": db.list_drafts()}

    @server.tool()
    def get_draft(draft_id: int) -> dict:
        """Read a saved draft including its Markdown body."""
        draft = db.get_draft(draft_id)
        if draft is None:
            raise ValueError("Draft not found")
        return {"draft": draft}

    @server.tool()
    def update_draft(draft_id: int, title: str, body_markdown: str) -> dict:
        """Save user-approved draft edits; the previous version is retained in revision history."""
        draft = db.update_draft(draft_id, title, body_markdown)
        if draft is None:
            raise ValueError("Draft not found")
        return {"draft": draft}

    @server.tool()
    def generate_platform_variant(draft_id: int, platform: str) -> dict:
        """Generate a separately stored platform-specific Markdown variant. Does not publish."""
        draft = db.get_draft(draft_id)
        if draft is None:
            raise ValueError("Draft not found")
        profile = get_platform_profile(platform)
        client = OpenAICompatibleClient(resolve_ai_config())
        brief = ResearchBriefBuilder(db).build(draft["topic_id"])
        body = generate_platform_variant_with_ai(client, draft, brief, profile)
        variant = db.save_draft_variant(draft_id, profile["id"], body, client.config.model)
        return {"variant": variant, "notice": "Markdown variant only; not published."}

    @server.tool()
    def export_draft(draft_id: int, format: str = "markdown") -> str:
        """Export a draft as Markdown or basic inline-styled WeChat HTML."""
        draft = db.get_draft(draft_id)
        if draft is None:
            raise ValueError("Draft not found")
        if format == "markdown":
            return draft["body_markdown"]
        if format == "html":
            return render_wechat_html(draft["body_markdown"], draft["title"])
        raise ValueError("format must be markdown or html")

    @server.tool()
    def get_overview() -> dict:
        """Read the workbench overview: counts, 14-day item trend, upcoming calendar and recent topics/items."""
        return db.overview()

    @server.tool()
    def create_topic_from_item(item_id: int) -> dict:
        """Turn one collected feed item into a scored topic candidate (single-source evidence)."""
        item = db.get_item(item_id)
        if item is None:
            raise ValueError("Item not found")
        return {"topic": TopicEngine(db).candidate_from_item(item)}

    @server.tool()
    def compose_draft(draft_id: int, action: str) -> dict:
        """Ask the configured AI to suggest titles or polish/shorten/expand/outline/hook a draft. Never overwrites the draft."""
        draft = db.get_draft(draft_id)
        if draft is None:
            raise ValueError("Draft not found")
        client = OpenAICompatibleClient(resolve_ai_config())
        action = (action or "titles").strip().lower()
        if action == "titles":
            return {"titles": suggest_draft_titles(client, draft)}
        if action not in {"polish", "shorten", "expand", "outline", "hook"}:
            raise ValueError("action must be titles, polish, shorten, expand, outline or hook")
        return {"action": action, "result": compose_draft_text(client, draft, action)}

    return server


def main() -> None:
    create_mcp_server().run(transport="stdio")


if __name__ == "__main__":
    main()
