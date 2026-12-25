# Platform integration research

Last reviewed: 2026-12-25

This is an implementation-planning snapshot, not a promise that every capability is available to every creator account. The platform's current documentation, app review, account type, region, scopes and service entitlements must be checked again before enabling a connector.

## Capability matrix

| Platform | Account authorization / identity | Read own account or content data | Publish | Current engineering decision |
|---|---|---|---|---|
| WeChat Official Accounts | Official account credentials and third-party platform authorization are distinct integration modes; do not assume a generic social OAuth flow. | Official APIs expose draft/content and analytics surfaces subject to account eligibility. | Official draft and publish endpoints exist; publishing eligibility and event/status handling must be checked per account type. | Candidate for first article workflow after official-doc verification and account-type test. |
| Douyin | OAuth authorization-code flow and open_id identity; MediaForge implements server-side authorization, basic profile read and image-text submission. | Basic public profile is implemented; other content/analytics endpoints remain permission-scoped and not yet integrated. | Image-text creation and video creation APIs exist; image-text submission requires application permission and user authorization. | Account OAuth/profile read and confirmed image-text submission are implemented. Video publishing, analytics and provider review-status polling remain separate work. |
| Xiaohongshu | Official Open Platform documents authorization status, authorization page, code exchange, access-token refresh/validation, user info and revoke flows. | User basic profile is documented; further data scope must be checked per API. | The API reference inspected did not establish a generally available note-publishing endpoint. | Implement account authorization/profile only after app approval; keep publishing unavailable until a documented endpoint is confirmed. |
| Weibo | Official Weibo CLI documents OAuth login and account/entitlement inspection. | Official services expose authorized account content, counts, statistics and analytics, with developer verification and service/credit prerequisites. | Official service catalog includes text and image publishing APIs; service permissions and quotas apply. | Consider an optional official CLI/provider adapter first, with explicit service/credit preflight and AI-content labeling. |
| Zhihu | Official OAuth integration supports third-party login and authorized user information; the data platform also issues Access Secret credentials for API access. | Official docs list creator-content and creator analytics APIs; self-data and other-user OAuth access have different rules. | The inspected official docs did not establish an authorized article-publishing endpoint. | Read-only account/content analytics candidate; do not promise publishing. |
| Toutiao | Official Douyin Open Platform integration is the documented linked-account path for the reviewed publishing solution. | The reviewed solution includes viewing authorized account videos and playback/interaction data. | The reviewed official solution supports short video only; it explicitly excludes Toutiao articles and micro-headlines. | Implement only supported video capability if account and app qualify; article publishing remains manual. |
| Baijiahao | No sufficiently authoritative, current official API authorization reference was verified in this review. | Not confirmed. | Not confirmed. | Manual publishing/export only until official documentation and permissions are verified. |

## Verified official documentation

### Douyin

- [Get authorization code](https://developer.open-douyin.com/docs/resource/zh-CN/dop/develop/openapi/account-permission/): documents the browser authorization page, authorization-code callback, state, exact HTTPS redirect URI and requested scopes.
- [Exchange authorization code for access token](https://developer.open-douyin.com/docs/resource/zh-CN/dop/develop/openapi/account-permission/get-access-token/): documents the server-side form-encoded token exchange and recommends keeping access tokens on the server.
- [Get public user profile](https://developer.open-douyin.com/docs/resource/zh-CN/dop/develop/openapi/account-permission/get-account-open-info): documents the user_info scope and profile identity fields.
- [Refresh access token](https://developer.open-douyin.com/docs/resource/zh-CN/dop/develop/openapi/account-permission/refresh-access-token): documents the refresh-token lifecycle and reauthorization requirements.
- [Upload image](https://developer.open-douyin.com/docs/resource/zh-CN/dop/develop/openapi/video-management/douyin/create-image-text/image-upload): documents the media upload endpoint and its authorization requirements.
- [Create image-text content](https://developer.open-douyin.com/docs/resource/zh-CN/dop/develop/openapi/video-management/douyin/create-image-text/create-image-text): documents `video.create.bind`, application permission and user authorization; image-text publication is subject to platform review.
- [Create video](https://open.douyin.com/platform/resource/docs/openapi/video-management/douyin/create/create-video/): documents `video.create`, user authorization and explicit user awareness for third-party publishing actions.
- [Video basic information](https://developer.open-douyin.com/docs/resource/zh-CN/dop/develop/openapi/interaction-management/posting-task/video-basic-info): documents an authorized, permission-scoped content information endpoint.

### Xiaohongshu

- [Open Platform API reference](https://openaccount.xiaohongshu.com/docs/api-reference): documents authorization status, authorization page, code exchange, access-token refresh/validation, user information and revocation.

### Zhihu

- [OAuth integration](https://developer.zhihu.com/docs?key=zhihu_oauth_integrated): describes OAuth 2.0 authorization-code flow, application approval/credentials and authorized user information.
- [User content API](https://developer.zhihu.com/docs?key=user_contents): describes reading the authorized user's public creator content and the distinction between self-data and OAuth-authorized other-user data.
- [Zhihu Open Platform](https://developer.zhihu.com/): lists creator content and account analytics APIs.

### Weibo

- [Official Weibo CLI manual](https://open.weibo.com/cli/quickstart): documents OAuth login, developer verification, service activation, account inspection, command discovery and quotas/credits.
- [Official Weibo API catalog](https://openapi.sc.weibo.com/api/list?type=3): lists authorized-account content and write capabilities, including status publishing and image publishing.
- [Official Weibo analytics API catalog](https://openapi.sc.weibo.com/api/list?type=2): lists authorized-account behavior, content and audience analytics endpoints.

### Toutiao

- [Toutiao content publishing integration](https://open.douyin.com/platform/resource/docs/ability/content-management/toutiao-publish-solution): the reviewed integration supports short-video publishing and authorized-account video metrics, but does not support Toutiao articles or micro-headlines.

### WeChat Official Accounts

- [Official draft creation documentation](https://developers.weixin.qq.com/doc/offiaccount/Draft_Box/Add_draft.html)
- [Official publish documentation](https://developers.weixin.qq.com/doc/offiaccount/Publish/Publish.html)
- [Official graphic analysis data documentation](https://developers.weixin.qq.com/doc/offiaccount/Analytics/Graphic_Analysis_Data_Interface.html)

The WeChat endpoints above are discovery references. Before implementation, verify the current official documentation and account eligibility directly in the official console, including account type, authentication, IP allowlist, draft/media constraints, publish permission and publish-result notification requirements.

## Security and product rules

1. Never ask users for platform passwords or reuse browser cookies.
2. Each provider adapter declares separate capabilities: connect, identity, content read, analytics read, draft create, media upload and publish.
3. Store access and refresh tokens only after implementing authenticated encryption at rest; redact credentials from logs, traces, errors and API responses.
4. Request minimum scopes and explain them before redirecting to the provider.
5. Support disconnect/revocation and token expiry/refresh state.
6. Show provider/account identity and exact content preview before every write operation.
7. Require a fresh explicit user confirmation for publish, delete, comment or other consequential actions.
8. Persist idempotency keys and provider submission IDs; distinguish accepted, processing, published, rejected and unknown states.
9. Never label a queued submission as published. Confirm via provider status or callback.
10. If a capability is not available for the app, account type, region or service tier, expose a manual export/checklist instead.

## Next implementation order

1. [x] Provider capability registry and account-connection data model with encrypted token storage.
2. [x] OAuth state validation, callback allowlist and encrypted token vault.
3. [x] First provider connector end-to-end: Douyin OAuth, account identity, basic profile read and explicit access-token refresh.
4. [x] Douyin image-text submission with media upload, preview, explicit confirmation and local idempotency; next hardening step is provider-side moderation-status reconciliation.
5. Next: normalized analytics schema and comparison/diagnostic feedback loop.


## Implemented connector slice: Douyin account identity and image-text submission

The current code implements the official website-app authorization-code path, basic profile read, explicit access-token refresh, image upload and image-text submission:

1. The workspace requests an OAuth start from the local API; the server builds the official authorization URL using a configured Client Key, registered HTTPS callback and minimum configured scopes.
2. A random, short-lived, single-use state is stored server-side. The callback validates the exact configured redirect and Host, consumes state once, and exchanges the one-time code on the server.
3. The server calls the official user-info endpoint, verifies that its open_id matches the token response, and stores the access/refresh tokens using the AES-GCM vault.
4. The workspace receives only account metadata; token values are never returned to the browser. OAuth callback query values are excluded from request logs.
5. For publishing, the creator uploads 1–30 JPEG/PNG/WebP images (each at most 20 MiB), reviews caption and visibility, then explicitly confirms. MediaForge checks account scope and uploaded-image ownership, records a local idempotency key before the provider call, and stores the provider item/video identifiers.

Provider configuration uses environment variables documented in [.env.example](../.env.example). The exact callback URI must be registered in the Douyin developer console and match MEDIAFORGE_DOUYIN_REDIRECT_URI. The default scope is user_info; add video.create.bind only after the application has been approved for the corresponding publish capability. Douyin's reviewed website-app authorization documentation describes state but does not document PKCE parameters, so the adapter does not send PKCE parameters to the provider.

**Implemented after account authorization:** an explicit user-triggered access-token refresh operation. Automatic background refresh and refresh-token renewal are not implemented.

**Not implemented in this slice:** remote disconnect/revoke, content listing, analytics, video publishing and provider-side review-status polling. Clearing a connection in MediaForge erases local token material only; users must separately revoke provider-side authorization in Douyin's authorization management until a remote revoke endpoint is implemented.
