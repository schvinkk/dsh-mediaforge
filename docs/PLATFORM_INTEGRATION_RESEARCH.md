# Platform integration research

Last reviewed: 2026-12-25

This is an implementation-planning snapshot, not a promise that every capability is available to every creator account. The platform's current documentation, app review, account type, region, scopes and service entitlements must be checked again before enabling a connector.

## Capability matrix

| Platform | Account authorization / identity | Read own account or content data | Publish | Current engineering decision |
|---|---|---|---|---|
| WeChat Official Accounts | Direct AppID/AppSecret credentials (not OAuth); MediaForge encrypts AppSecret and access_token. Display name is user-supplied, not verified. | Local drafts and provider publish status are available. The four maintained published-content analytics interfaces are integrated; each account must independently qualify for the relevant certified-enterprise API permissions. | Draft creation, media upload, freepublish submission and status polling are implemented; publish eligibility remains account-specific. | Connected service accounts can use the article workflow; account eligibility is never inferred from AppID. |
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
- [Create image-text content](https://developer.open-douyin.com/docs/resource/zh-CN/dop/develop/openapi/video-management/douyin/create-image-text/create-image-text): documents `video.create`, application permission and user authorization; image-text publication is subject to platform review.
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
- [Published-content daily read data](https://developers.weixin.qq.com/doc/service/api/wedata/news/api_getarticleread)
- [Published-content daily share data](https://developers.weixin.qq.com/doc/service/api/wedata/news/api_getarticleshare)
- [Published-content account summary](https://developers.weixin.qq.com/doc/service/api/wedata/news/api_getbizsummary)
- [Published-content article detail](https://developers.weixin.qq.com/doc/service/api/wedata/news/api_getarticletotaldetail)

The connector now implements the four current published-content analytics endpoints. Data begins 2025-11-01; requests must end no later than yesterday in China Standard Time. Daily read, daily share and article detail are single-day requests; account summary supports at most 30 calendar days per request. Empty lists are retained as provider responses and are not rewritten as zero metrics. The reviewed documentation limits this analytics set to eligible verified enterprise-subject accounts; a valid AppID/access_token does not establish permission. A provider permission error (48001/61007) is displayed as a permission issue, not as an empty report.

The WeChat endpoints above are implementation references. The connector uses the stable-token, media, draft/add, freepublish/submit and freepublish/get endpoints. Publishing remains conditional on current account eligibility and actual API permissions; the connector does not claim that every connected account can publish.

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
5. [x] Second provider workflow: WeChat Official Account AppID/AppSecret, encrypted credentials, media upload, sanitized draft creation, explicit publish submission and remote status polling.
6. [x] WeChat published-content analytics: maintained daily reading, daily sharing, account summary and article-detail APIs with date/permission validation.
7. Next: normalized cross-platform analytics schema and comparison/diagnostic feedback loop.


## Implemented connector slice: Douyin account identity and image-text submission

The current code implements the official website-app authorization-code path, basic profile read, explicit access-token refresh, image upload and image-text submission:

1. The workspace requests an OAuth start from the local API; the server builds the official authorization URL using a configured Client Key, registered HTTPS callback and minimum configured scopes.
2. A random, short-lived, single-use state is stored server-side. The callback validates the exact configured redirect and Host, consumes state once, and exchanges the one-time code on the server.
3. The server calls the official user-info endpoint, verifies that its open_id matches the token response, and stores the access/refresh tokens using the AES-GCM vault.
4. The workspace receives only account metadata; token values are never returned to the browser. OAuth callback query values are excluded from request logs.
5. For publishing, the creator uploads 1–30 JPEG/PNG/WebP images (each at most 20 MiB), reviews caption and visibility, then explicitly confirms. MediaForge checks account scope and uploaded-image ownership, records a local idempotency key before the provider call, and stores the provider item/video identifiers.

Provider configuration uses environment variables documented in [.env.example](../.env.example). For the standalone local service, the callback path is `/oauth/douyin/callback`; for the hosted site, register `https://xiaokai-useful-box.us.ci/mediaforge/oauth/douyin/callback`. The exact callback URI must match `MEDIAFORGE_DOUYIN_REDIRECT_URI`. The default scope is user_info; add video.create only after the application has been approved for the corresponding publish capability. Douyin's reviewed website-app authorization documentation describes state but does not document PKCE parameters, so the adapter does not send PKCE parameters to the provider.

**Implemented after account authorization:** an explicit user-triggered access-token refresh operation. Automatic background refresh and refresh-token renewal are not implemented.

**Not implemented in this slice:** remote disconnect/revoke, content listing, analytics, video publishing and provider-side review-status polling. Clearing a connection in MediaForge erases local token material only; users must separately revoke provider-side authorization in Douyin's authorization management until a remote revoke endpoint is implemented.


## Implemented connector slice: WeChat Official Account article workflow

The WeChat adapter uses direct Official Account AppID/AppSecret credentials; it is deliberately not described as OAuth and never asks for a WeChat user password. AppSecret and access_token are encrypted at rest. The account label is supplied by the user and is not presented as a verified profile name. The owner must configure the server IP allowlist in the WeChat public-platform console.

Implemented capabilities:

1. Validate AppID/AppSecret by requesting a stable access token; encrypt AppSecret and access_token in the server-side AES-GCM vault.
2. Refresh access_token before expiry when a provider operation needs it; never return AppSecret or access_token to the browser.
3. Upload a JPEG permanent thumbnail cover (maximum 64 KiB) and JPG/PNG body images (each less than 1 MiB) through the WeChat media APIs.
4. Create a draft using a sanitized HTML allowlist. Inline images must be URLs previously returned by WeChat's uploadimg endpoint for the same account; external image URLs and script/style/iframe content are rejected or removed.
5. Require an explicit per-submission confirmation and local idempotency key before calling freepublish/submit. Query freepublish/get and only treat publish_status=0 as published.
6. If a submission response is uncertain, block retries until the user checks the WeChat backend and explicitly confirms that no article was published.

**Eligibility boundary:** WeChat's publish-capability guidance states that personal-subject accounts, uncertified enterprise-subject accounts and accounts that cannot be certified lose access to the relevant publish APIs from July 2025. MediaForge does not infer publish permission from a successful token exchange. Draft creation, publish submission and actual publish status are separate capabilities.

**Not implemented:** verified account profile identity, remote credential revoke, remote draft editing/deletion/listing, bulk publishing and automated analytics-to-content feedback. The GET /wechat/drafts endpoint lists only locally tracked drafts; it does not fetch the complete remote WeChat draft box.
