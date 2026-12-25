"""Auditable platform integration capability catalog.

This catalog reports researched API capability boundaries; it does not imply a live connector.
"""
from __future__ import annotations


PLATFORM_INTEGRATIONS = (
    {
        "id": "wechat",
        "label": "微信公众号",
        "connector_status": "direct_api_publish_and_analytics_implemented",
        "authorization": "公众号 AppID/AppSecret 直连（非 OAuth）；AppSecret 在 MediaForge 服务端加密保存",
        "account_read": "app_id_user_supplied_not_verified",
        "content_read": "documented_with_account_permissions",
        "analytics_read": "implemented_verified_enterprise_account_required",
        "draft_create": "implemented",
        "publish": "implemented_eligibility_and_review_required",
        "media_upload": "implemented_cover_and_inline_images",
        "notes": "已实现 AppID/AppSecret 验证、加密存储、稳定 access_token、封面/正文图片上传、草稿、提交发布、状态回查，以及四个新版本发表内容统计接口。统计数据从 2025-11-01 起、只能查询至中国时区昨日；阅读/分享/单篇详情按单日查询，账号概况单次最多 30 天。统计接口仅限符合当前认证要求的企业主体账号，空数据不等于零阅读；发布资格仍需单独核验。",
        "docs": [
            "https://developers.weixin.qq.com/doc/offiaccount/Draft_Box/Add_draft.html",
            "https://developers.weixin.qq.com/doc/offiaccount/Publish/Publish.html",
            "https://developers.weixin.qq.com/doc/offiaccount/Analytics/Graphic_Analysis_Data_Interface.html",\n            "https://developers.weixin.qq.com/doc/service/api/wedata/news/api_getarticleread",\n            "https://developers.weixin.qq.com/doc/service/api/wedata/news/api_getarticleshare",\n            "https://developers.weixin.qq.com/doc/service/api/wedata/news/api_getbizsummary",\n            "https://developers.weixin.qq.com/doc/service/api/wedata/news/api_getarticletotaldetail",
        ],
    },
    {
        "id": "douyin",
        "label": "抖音",
        "connector_status": "account_and_image_text_publish_implemented",
        "authorization": "官方 OAuth 用户授权；MediaForge 已实现基础资料读取，发布 scope 需另行申请",
        "account_read": "documented_permission_scoped",
        "content_read": "documented_permission_scoped",
        "analytics_read": "documented_permission_scoped",
        "draft_create": "not_confirmed",
        "publish": "documented_application_permission_and_user_consent",
        "media_upload": "documented_permission_scoped",
        "notes": "MediaForge 已实现 OAuth、基础资料读取、图片上传和图文投稿；图文投稿要求 video.create.bind 应用权限、用户授权和逐次确认，提交后进入平台审核。视频发布和数据分析尚未实现。",
        "docs": [
            "https://developer.open-douyin.com/docs/resource/zh-CN/dop/develop/openapi/video-management/douyin/create-image-text/create-image-text",
            "https://open.douyin.com/platform/resource/docs/openapi/video-management/douyin/create/create-video/",
        ],
    },
    {
        "id": "xiaohongshu",
        "label": "小红书",
        "connector_status": "not_implemented",
        "authorization": "官方开放平台 OAuth 授权、换取/刷新 token、校验与撤销",
        "account_read": "documented_basic_profile",
        "content_read": "not_verified",
        "analytics_read": "not_verified",
        "draft_create": "not_verified",
        "publish": "not_verified",
        "media_upload": "not_verified",
        "notes": "已核实授权与用户基础信息接口；当前公开 API 参考尚未确认笔记发布能力。",
        "docs": ["https://openaccount.xiaohongshu.com/docs/api-reference"],
    },
    {
        "id": "weibo",
        "label": "微博",
        "connector_status": "not_implemented",
        "authorization": "官方 OAuth / Weibo CLI；需开发者认证和服务开通",
        "account_read": "documented_service_entitlement_required",
        "content_read": "documented_service_entitlement_required",
        "analytics_read": "documented_service_entitlement_and_quota",
        "draft_create": "not_confirmed",
        "publish": "documented_service_entitlement_and_quota",
        "media_upload": "documented_service_entitlement_and_quota",
        "notes": "发布及分析能力受服务套餐、积分、认证和接口配额限制；AI 生成内容需遵循平台标识要求。",
        "docs": [
            "https://open.weibo.com/cli/quickstart",
            "https://openapi.sc.weibo.com/api/list?type=3",
            "https://openapi.sc.weibo.com/api/list?type=2",
        ],
    },
    {
        "id": "zhihu",
        "label": "知乎",
        "connector_status": "not_implemented",
        "authorization": "OAuth 2.0 用户授权；数据平台 Access Secret 用于接口调用",
        "account_read": "documented",
        "content_read": "documented_scope_dependent",
        "analytics_read": "creator_analytics_documented",
        "draft_create": "not_verified",
        "publish": "not_verified",
        "media_upload": "not_verified",
        "notes": "已确认 OAuth、用户内容和创作数据 API；未确认文章发布 API。",
        "docs": [
            "https://developer.zhihu.com/docs?key=zhihu_oauth_integrated",
            "https://developer.zhihu.com/docs?key=user_contents",
            "https://developer.zhihu.com/",
        ],
    },
    {
        "id": "toutiao",
        "label": "今日头条",
        "connector_status": "not_implemented",
        "authorization": "抖音开放平台关联账号授权流程",
        "account_read": "documented_for_authorized_video_account",
        "content_read": "documented_for_authorized_video_account",
        "analytics_read": "documented_video_playback_and_interaction",
        "draft_create": "not_supported_in_reviewed_solution",
        "publish": "video_only_documented",
        "media_upload": "video_upload_documented",
        "notes": "已核实方案仅支持短视频，不支持头条文章或微头条发布。",
        "docs": ["https://open.douyin.com/platform/resource/docs/ability/content-management/toutiao-publish-solution"],
    },
    {
        "id": "baijiahao",
        "label": "百度百家号",
        "connector_status": "not_implemented",
        "authorization": "not_verified",
        "account_read": "not_verified",
        "content_read": "not_verified",
        "analytics_read": "not_verified",
        "draft_create": "not_verified",
        "publish": "not_verified",
        "media_upload": "not_verified",
        "notes": "当前未核实足够权威且最新的官方 API 文档；仅提供人工发布导出。",
        "docs": [],
    },
)


def list_platform_integrations() -> list[dict]:
    """Return a defensive copy of the researched integration catalog."""
    return [
        {**entry, "docs": list(entry["docs"])}
        for entry in PLATFORM_INTEGRATIONS
    ]


def get_platform_integration(platform: str) -> dict:
    key = str(platform).strip().lower()
    for entry in PLATFORM_INTEGRATIONS:
        if entry["id"] == key:
            return {**entry, "docs": list(entry["docs"])}
    raise ValueError("Unsupported platform integration: " + key)
