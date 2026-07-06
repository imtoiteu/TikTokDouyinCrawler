# Audit & Remediation Notes

This fork was audited and patched for reliability, diagnostics, and safe configuration.
It is a downstream copy of
[Evil0ctal/Douyin_TikTok_Download_API](https://github.com/Evil0ctal/Douyin_TikTok_Download_API)
(Apache-2.0). No aggressive anti-bot bypassing was added — the changes improve correctness,
error visibility, and graceful degradation only.

## Platform status (as tested)

| Platform | Function | Status |
|----------|----------|--------|
| Bilibili | video metadata via `/api/hybrid/video_data` | ✅ Works (no auth) |
| TikTok   | `get_sec_user_id` (HTML scrape) | ✅ Works |
| TikTok   | `fetch_user_post` / user homepage videos | ❌ Blocked by risk control |
| TikTok   | single video / batch parse (mobile feed) | ❌ Blocked (HTTP 429 on datacenter IP) |
| Douyin   | video metadata | ❌ Blocked (stale cookie + risk control) |

### Why TikTok fails (root cause, evidence-based)
TikTok's web post-list endpoint (`https://www.tiktok.com/api/post/item_list/`) returns
**HTTP 200 with `content-length: 0`** — a silent risk-control soft-block — even though the
request is signed (X-Bogus) and carries a fresh `msToken`. The mobile feed endpoint
(`api22-normal-c-alisg.tiktokv.com/aweme/v1/feed/`) returns **HTTP 429** from datacenter IPs.
The bundled X-Bogus signing scheme and the placeholder `x-ladon` header are not accepted by
current TikTok. **This is not fixable by configuration alone from a datacenter IP.** A valid
logged-in cookie **and** a residential proxy would be required, and even then reliability is
not guaranteed. For production TikTok use, prefer an official/paid API.

## Changes in this fork

1. **`crawlers/tiktok/web/models.py`** — `UserPost` model no longer uses a stale hard-coded
   `WebIdLastTime` (`1714385892`) or a stale hard-coded `msToken`; both are now generated
   dynamically. Removed the dead `_signature` field (Pydantic v2 dropped it as a private attr,
   so it was never sent).
2. **`crawlers/base_crawler.py`** — empty-response logging now records status code, key
   response headers (incl. `x-tt-logid`), the first 500 chars of the body, the endpoint and the
   crawler class. **Sensitive query params (`msToken`, `X-Bogus`, signatures, …) are redacted**
   from logged URLs so tokens no longer leak into `logs/`.
3. **`app/web/views/ParseUserPost.py`** (new) + **`app/web/app.py`** — the Web UI
   "Parse User Homepage Video" option is now wired to real logic (extract `secUid` →
   `fetch_user_post` → render list with `cursor`/`hasMore` pagination). When TikTok returns an
   empty/blocked response it shows a clear, honest risk-control message instead of a fake result.
   (Previously it only printed "Not yet open, please look forward to it~".)
4. **Config scrub** — the committed stale demo cookies in `crawlers/tiktok/web/config.yaml`
   and `crawlers/douyin/web/config.yaml` were replaced with placeholders. Put your **own**
   browser cookie there locally; do not commit it.
5. **`.gitignore`** — added `logs/`, `app.log`, `server.pid`.
6. **`run_server.sh` / `stop_server.sh`** — reliable start/stop helpers.

## Configuring your own cookies (local only)

- TikTok web: edit `crawlers/tiktok/web/config.yaml` → `TokenManager.tiktok.headers.Cookie`
- Douyin web: edit `crawlers/douyin/web/config.yaml` → `TokenManager.tiktok.headers.Cookie`
- Also update the matching `User-Agent` to the browser you copied the cookie from.
- Restart with `sh run_server.sh` (or your process manager). **Never commit real cookies.**
