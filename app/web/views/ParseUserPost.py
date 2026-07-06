# ==============================================================================
# TikTok 用户主页视频解析视图 (TikTok user-homepage video parsing view)
#
# 该视图把原先的占位选项 "解析用户主页视频 / Parse User Homepage Video" 接上真实逻辑：
#   1. 输入 TikTok 用户主页 URL
#   2. 用现有的 SecUserIdFetcher 提取 secUid（HTML 抓取，通常可用）
#   3. 调用 TikTokWebCrawler.fetch_user_post 获取作品列表
#   4. 渲染 itemList，支持 cursor / hasMore 翻页
#   5. 若 TikTok 风控返回空响应，则显示清晰的说明，而不是假装成功
#
# 注意 (IMPORTANT): TikTok 的 web 作品列表接口 (api/post/item_list) 目前在数据中心 IP 上
# 通常返回 HTTP 200 + 空 body（风控软封锁）。因此本功能是否能返回 itemList 取决于运行环境、
# 有效的 Cookie 以及是否使用住宅代理。代码本身不做任何激进的反爬绕过。
# (Whether itemList is returned depends on environment / valid cookie / residential proxy.
#  This code performs NO aggressive anti-bot bypass — it just surfaces the real result honestly.)
# ==============================================================================

import asyncio

from pywebio.input import input, actions, TEXT
from pywebio.output import (
    put_markdown, put_error, put_warning, put_info, put_success,
    put_table, put_link, put_image, put_html, use_scope, clear,
)

from app.web.views.ViewsUtils import ViewsUtils
from crawlers.tiktok.web.web_crawler import TikTokWebCrawler

TikTokWebCrawler = TikTokWebCrawler()

# 每页拉取的作品数量 (Number of posts fetched per page)
PAGE_SIZE = 10


def _risk_control_notice(detail: str = "") -> None:
    """显示统一的风控 / 空响应说明 (Show a consistent risk-control / empty-response notice)."""
    put_html("<hr>")
    put_error(ViewsUtils.t(
        "TikTok 没有返回作品列表。",
        "TikTok did not return a post list."))
    put_markdown(ViewsUtils.t("> 可能的原因:", "> Possible reasons:"))
    put_markdown(ViewsUtils.t(
        "- **接口风控**: TikTok 的 web 作品列表接口对数据中心 IP 经常返回 HTTP 200 但空内容。",
        "- **Risk control**: TikTok's web post-list endpoint often returns HTTP 200 with an empty body for datacenter IPs."))
    put_markdown(ViewsUtils.t(
        "- **Cookie 失效或缺失**: 请在 `crawlers/tiktok/web/config.yaml` 中填入你自己浏览器的有效 Cookie。",
        "- **Stale/missing cookie**: put your own valid browser cookie into `crawlers/tiktok/web/config.yaml`."))
    put_markdown(ViewsUtils.t(
        "- **签名过期**: 该项目使用的 X-Bogus 签名方案可能已不被 TikTok 接受。",
        "- **Outdated signature**: the X-Bogus signing scheme used here may no longer be accepted by TikTok."))
    put_markdown(ViewsUtils.t(
        "- 建议: 使用住宅代理 / 有效登录 Cookie，或改用官方/付费 API。",
        "- Suggestion: use a residential proxy / valid logged-in cookie, or an official/paid API."))
    if detail:
        put_markdown("> " + ViewsUtils.t("详情", "Detail") + ": `%s`" % detail)
    put_html("<hr>")


def _render_items(item_list: list, page_no: int) -> None:
    """渲染一页作品 (Render one page of posts)."""
    with use_scope("page_%d" % page_no):
        put_markdown("### " + ViewsUtils.t("第 %d 页作品" % page_no, "Page %d" % page_no))
        for idx, item in enumerate(item_list, start=1):
            item_id = item.get("id") or item.get("aweme_id") or ""
            desc = item.get("desc") or ""
            author = item.get("author") or {}
            unique_id = author.get("uniqueId") or author.get("unique_id") or ""
            stats = item.get("stats") or item.get("statistics") or {}
            video = item.get("video") or {}
            cover = video.get("cover") or video.get("originCover") or ""
            # 该作品的标准 TikTok 网页链接，可交给批量解析 / 下载接口
            web_url = "https://www.tiktok.com/@%s/video/%s" % (unique_id, item_id) if item_id else ""

            rows = [
                [ViewsUtils.t("字段", "Field"), ViewsUtils.t("内容", "Content")],
                [ViewsUtils.t("作品 ID", "Video ID"), item_id],
                [ViewsUtils.t("描述", "Description"), desc],
                [ViewsUtils.t("播放", "Plays"), str(stats.get("playCount", ""))],
                [ViewsUtils.t("点赞", "Likes"), str(stats.get("diggCount", ""))],
                [ViewsUtils.t("评论", "Comments"), str(stats.get("commentCount", ""))],
            ]
            if cover:
                rows.insert(1, [ViewsUtils.t("封面", "Cover"), put_image(cover, width="40%")])
            if web_url:
                rows.append([ViewsUtils.t("链接", "URL"),
                             put_link(ViewsUtils.t("点击查看", "Open"), web_url, new_window=True)])
                rows.append([ViewsUtils.t("下载(无水印)", "Download (no watermark)"),
                             put_link(ViewsUtils.t("点击下载", "Download"),
                                      "/api/download?url=%s&prefix=true&with_watermark=false" % web_url,
                                      new_window=True)])
            put_table(rows)
            put_html("<hr>")


def parse_user_post():
    """入口: 解析 TikTok 用户主页作品列表 (Entry: parse a TikTok user's post list)."""
    profile_url = input(
        ViewsUtils.t("请粘贴 TikTok 用户主页链接 (例如 https://www.tiktok.com/@tiktok)",
                     "Paste a TikTok profile URL (e.g. https://www.tiktok.com/@tiktok)"),
        type=TEXT, required=True,
        placeholder="https://www.tiktok.com/@username")

    with use_scope("status"):
        put_warning(ViewsUtils.t("正在提取 secUid 并请求作品列表，请稍候…",
                                 "Extracting secUid and requesting posts, please wait…"))

    # 步骤 1: 提取 secUid（HTML 抓取，通常可用）
    try:
        sec_uid = asyncio.run(TikTokWebCrawler.get_sec_user_id(profile_url))
    except Exception as e:
        clear("status")
        put_error(ViewsUtils.t("无法从该链接提取 secUid，请检查链接是否为有效的 TikTok 用户主页。",
                               "Could not extract secUid from that URL — check it is a valid TikTok profile."))
        _risk_control_notice(str(e))
        put_link(ViewsUtils.t("返回首页", "Back to home"), "/")
        return

    clear("status")
    put_info(ViewsUtils.t("已获取 secUid: ", "Got secUid: ") + sec_uid)

    # 步骤 2: 分页拉取作品 (Paginate through posts)
    cursor = 0
    page_no = 0
    total = 0
    while True:
        page_no += 1
        try:
            resp = asyncio.run(
                TikTokWebCrawler.fetch_user_post(secUid=sec_uid, cursor=cursor,
                                                 count=PAGE_SIZE, coverFormat=2))
        except Exception as e:
            _risk_control_notice(str(e))
            break

        item_list = (resp or {}).get("itemList") or []
        if not item_list:
            _risk_control_notice(ViewsUtils.t("响应中没有 itemList 字段。",
                                              "No itemList field in the response."))
            break

        _render_items(item_list, page_no)
        total += len(item_list)

        has_more = bool((resp or {}).get("hasMore"))
        cursor = (resp or {}).get("cursor", cursor)
        if not has_more:
            put_success(ViewsUtils.t("已到最后一页，共 %d 个作品。" % total,
                                     "Reached the last page. %d posts total." % total))
            break

        # 询问是否继续翻页 (Ask whether to load the next page) — actions() 会阻塞等待用户点击
        choice = actions(
            label=ViewsUtils.t("还有更多作品，是否继续加载？", "More posts available — load next page?"),
            buttons=[
                {"label": ViewsUtils.t("加载下一页", "Load next page"), "value": "more"},
                {"label": ViewsUtils.t("停止", "Stop"), "value": "stop", "color": "secondary"},
            ])
        if choice != "more":
            put_success(ViewsUtils.t("已停止，共加载 %d 个作品。" % total,
                                     "Stopped. %d posts loaded." % total))
            break

    put_link(ViewsUtils.t("返回首页", "Back to home"), "/")
