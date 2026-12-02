if (!globalThis.__workCollectLoaded) {
  globalThis.__workCollectLoaded = true;

  function pushWork(found, seen, url, texts, thumb) {
    if (!url || seen.has(url)) return;
    seen.add(url);
    const clean = (texts || []).map((text) => String(text || "").replace(/\s+/g, " ").trim()).filter(Boolean);
    found.push({
      url,
      title: clean[0] || "",
      texts: clean.slice(0, 6),
      thumb: thumb || "",
    });
  }

  function networkFeeds() {
    try {
      const raw = JSON.parse(sessionStorage.getItem("__workCollectFeedV1") || "{}");
      const page = String(location.origin + location.pathname + location.search);
      if (Array.isArray(raw)) {
        // 旧格式：整站混在一起，换页时不可信，直接丢弃
        return [];
      }
      if (String(raw.page || "") !== page) return [];
      return Array.isArray(raw.items) ? raw.items : [];
    } catch (_error) {
      return [];
    }
  }

  function clearNetworkFeeds() {
    try {
      sessionStorage.removeItem("__workCollectFeedV1");
    } catch (_error) {
      /* ignore */
    }
  }

  function gatherNetwork(found, seen) {
    networkFeeds().forEach((item) => {
      pushWork(found, seen, item.url, item.texts || [item.title], item.thumb || "");
    });
  }

  function gatherDouyinCards(found, seen) {
    document.querySelectorAll("img").forEach((img) => {
      const title = (img.alt || "").replace(/\s+/g, " ").trim();
      if (title.length < 4) return;
      let blob = "";
      let node = img;
      for (let depth = 0; depth < 8 && node; depth += 1) {
        blob += " " + (node.id || "");
        if (node.getAttributeNames) {
          node.getAttributeNames().forEach((name) => {
            const value = node.getAttribute(name) || "";
            if (value.length && value.length < 400) blob += " " + value;
          });
        }
        node = node.parentElement;
      }
      const matched = blob.match(/(?:aweme_id|awemeId|modal_id|group_id)[^0-9]{0,12}(\d{15,20})/);
      if (!matched) return;
      pushWork(found, seen, "https://www.douyin.com/video/" + matched[1], [title], img.currentSrc || img.src || "");
    });
  }

  function gatherTikTokCards(found, seen) {
    const cards = [
      ...document.querySelectorAll('[data-e2e="search_top-item"], [data-e2e="search-card-video-caption"], a[href*="/video/"], a[href*="/photo/"]'),
    ];
    cards.forEach((node) => {
      if (node.closest && node.closest("nav, header, footer, [data-e2e='nav'], aside")) return;
      const anchor = node.closest("a[href*='/video/'], a[href*='/photo/']")
        || node.querySelector("a[href*='/video/'], a[href*='/photo/']")
        || (node.matches && node.matches("a[href*='/video/'], a[href*='/photo/']") ? node : null);
      if (!anchor || !anchor.href) return;
      const image = (anchor.querySelector && anchor.querySelector("img"))
        || (node.parentElement && node.parentElement.querySelector("img"));
      const text = ((node.innerText || anchor.getAttribute("aria-label") || "")).replace(/\s+/g, " ").trim().slice(0, 160);
      pushWork(found, seen, anchor.href, text ? [text] : [], image ? image.currentSrc || image.src || "" : "");
    });
  }

  function gatherKuaishouCards(found, seen) {
    // 只用当前页可见卡片/链接，不用整页 HTML 扫 photoId（会带进推荐与历史）
    document.querySelectorAll("a[href*='short-video'], a[href*='photoId='], [data-photo-id]").forEach((node) => {
      if (node.closest && node.closest("nav, header, footer, .sidebar, .recommend")) return;
      const href = node.href || "";
      const dataId = node.getAttribute("data-photo-id") || "";
      const fromHref = (href.match(/\/short-video\/([0-9A-Za-z_-]{4,})/) || href.match(/photoId=([0-9A-Za-z_-]{4,})/) || [])[1];
      const id = dataId || fromHref;
      if (!id) return;
      const image = node.querySelector && node.querySelector("img");
      const text = (node.innerText || node.getAttribute("title") || "").replace(/\s+/g, " ").trim().slice(0, 160);
      pushWork(
        found,
        seen,
        "https://www.kuaishou.com/short-video/" + id,
        text ? [text] : [],
        image ? image.currentSrc || image.src || "" : "",
      );
    });
  }

  function gatherYouTubeCards(found, seen) {
    const nodes = document.querySelectorAll(
      "ytd-video-renderer, ytd-rich-item-renderer, ytd-reel-item-renderer, ytd-grid-video-renderer, a#video-title, a#thumbnail, a[href*='/watch'], a[href*='/shorts/']",
    );
    nodes.forEach((node) => {
      if (node.closest && node.closest("ytd-guide-renderer, ytd-mini-guide-renderer, #guide, #nav, header, footer")) return;
      const anchor = node.closest("a[href*='/watch'], a[href*='/shorts/']")
        || node.querySelector("a[href*='/watch'], a[href*='/shorts/']")
        || (node.matches && node.matches("a[href*='/watch'], a[href*='/shorts/']") ? node : null);
      if (!anchor || !anchor.href) return;
      if (!/\/watch\?v=|\/shorts\//.test(anchor.href)) return;
      const root = node.closest("ytd-video-renderer, ytd-rich-item-renderer, ytd-reel-item-renderer, ytd-grid-video-renderer") || node;
      const titleNode = root.querySelector("#video-title, #video-title-link, yt-formatted-string#video-title");
      const title = ((titleNode && titleNode.textContent) || anchor.getAttribute("title") || anchor.getAttribute("aria-label") || "")
        .replace(/\s+/g, " ")
        .trim()
        .slice(0, 160);
      const image = root.querySelector("img");
      pushWork(found, seen, anchor.href, title ? [title] : [], image ? image.currentSrc || image.src || "" : "");
    });
  }

  function gatherBilibiliCards(found, seen) {
    document.querySelectorAll('a[href*="/video/"], a[href*="/bangumi/play/"]').forEach((anchor) => {
      const href = anchor.href || "";
      if (!/\/video\/(BV[\w]+|av\d+)/i.test(href) && !/\/bangumi\/play\/(ep|ss)\d+/i.test(href)) return;
      // 排除顶栏/侧栏/页脚/推荐位，避免把整站其它 BV 扫进来
      if (anchor.closest("nav, header, footer, .bili-header, .side-bar, .recommend, #biliMainHeader")) return;
      const root = anchor.closest(
        ".bili-video-card, .video-list-item, .video-item, .small-item, .list-box li, .season-item, .cube-list li, li, .bangumi-item",
      ) || anchor;
      const titleNode = root.querySelector
        ? root.querySelector(".bili-video-card__info--tit, .title, .info > a, p, .tt")
        : null;
      const title = ((titleNode && titleNode.textContent)
        || anchor.getAttribute("title")
        || anchor.innerText
        || "").replace(/\s+/g, " ").trim().slice(0, 160);
      const image = root.querySelector && root.querySelector("img");
      pushWork(found, seen, href, title ? [title] : [], image ? image.currentSrc || image.src || "" : "");
    });
  }

  function gatherXiaohongshuCards(found, seen) {
    // 只用当前页卡片链接，禁止整页 JSON 抽 note_id（会混入其它页缓存）
    document.querySelectorAll('a[href*="/explore/"], a[href*="/discovery/item/"], a[href*="/search_result/"]').forEach((anchor) => {
      if (anchor.closest && anchor.closest("nav, header, footer, .side-bar, .recommend")) return;
      const href = anchor.href || "";
      const id = (href.match(/\/(?:explore|discovery\/item)\/([0-9a-f]{16,})/i) || [])[1];
      if (!id) return;
      const root = anchor.closest("section, .note-item, .cover, div") || anchor;
      const title = ((root.querySelector && root.querySelector(".title, .footer .title, span")) || {}).textContent
        || anchor.getAttribute("title")
        || anchor.innerText
        || "";
      const image = root.querySelector && root.querySelector("img");
      pushWork(
        found,
        seen,
        "https://www.xiaohongshu.com/explore/" + id + (href.includes("xsec_token") ? href.slice(href.indexOf("?")) : ""),
        [String(title).replace(/\s+/g, " ").trim().slice(0, 160)].filter(Boolean),
        image ? image.currentSrc || image.src || "" : "",
      );
    });
  }

  function gatherXCards(found, seen) {
    document.querySelectorAll('a[href*="/status/"]').forEach((anchor) => {
      const href = anchor.href || "";
      if (!/\/status\/\d+/.test(href)) return;
      const root = anchor.closest("article, [data-testid='tweet'], div") || anchor;
      const text = ((root.innerText || anchor.innerText || "").replace(/\s+/g, " ").trim()).slice(0, 160);
      const image = root.querySelector && root.querySelector("img");
      pushWork(found, seen, href, text ? [text] : [], image ? image.currentSrc || image.src || "" : "");
    });
  }

  function gatherInstagramCards(found, seen) {
    document.querySelectorAll('a[href*="/reel/"], a[href*="/p/"], a[href*="/tv/"]').forEach((anchor) => {
      if (anchor.closest && anchor.closest("nav, header, footer, [role='navigation']")) return;
      const href = anchor.href || "";
      if (!/\/(reel|p|tv)\/[A-Za-z0-9_-]+/.test(href)) return;
      const root = anchor.closest("article, div") || anchor;
      const text = ((anchor.getAttribute("aria-label") || root.innerText || "").replace(/\s+/g, " ").trim()).slice(0, 160);
      const image = root.querySelector && root.querySelector("img");
      pushWork(found, seen, href, text ? [text] : [], image ? image.currentSrc || image.src || "" : "");
    });
  }

  function gatherFacebookCards(found, seen) {
    document.querySelectorAll('a[href*="/reel/"], a[href*="/videos/"], a[href*="/watch"], a[href*="video.php"]').forEach((anchor) => {
      const href = anchor.href || "";
      const ok = /\/reel\/\d+/.test(href)
        || /\/videos\/\d+/.test(href)
        || /[?&]v=\d+/.test(href);
      if (!ok) return;
      const root = anchor.closest("div") || anchor;
      const text = ((anchor.getAttribute("aria-label") || root.innerText || "").replace(/\s+/g, " ").trim()).slice(0, 160);
      const image = root.querySelector && root.querySelector("img");
      pushWork(found, seen, href, text ? [text] : [], image ? image.currentSrc || image.src || "" : "");
    });
  }

  function gatherWeiboCards(found, seen) {
    document.querySelectorAll('a[href*="/tv/show/"], a[href*="/status/"], a[href*="/detail/"]').forEach((anchor) => {
      const href = anchor.href || "";
      const root = anchor.closest(".card, .feed, .woo-panel, div") || anchor;
      const text = ((root.innerText || anchor.innerText || "").replace(/\s+/g, " ").trim()).slice(0, 160);
      const image = root.querySelector && root.querySelector("img");
      pushWork(found, seen, href, text ? [text] : [], image ? image.currentSrc || image.src || "" : "");
    });
    document.querySelectorAll('a[href^="https://weibo.com/"], a[href^="https://www.weibo.com/"]').forEach((anchor) => {
      const href = (anchor.href || "").split("?")[0];
      if (!/weibo\.com\/\d+\/[A-Za-z0-9]+$/.test(href)) return;
      const text = (anchor.innerText || "").replace(/\s+/g, " ").trim().slice(0, 160);
      pushWork(found, seen, href, text ? [text] : [], "");
    });
  }

  function gatherAnchorFallback(found, seen) {
    document.querySelectorAll("a[href]").forEach((anchor) => {
      const url = anchor.href || "";
      if (!url || seen.has(url)) return;
      if (!/(bilibili|douyin|xiaohongshu|rednote|xhslink|kuaishou|tiktok|youtube|youtu\.be|instagram|facebook|fb\.watch|weibo|x\.com|twitter)/i.test(url)) {
        return;
      }
      const image = anchor.querySelector("img");
      const texts = [];
      const attr = (anchor.getAttribute("title") || "").replace(/\s+/g, " ").trim();
      if (attr) texts.push(attr.slice(0, 160));
      let node = anchor;
      for (let depth = 0; depth < 5 && node; depth += 1) {
        const text = (node.innerText || "").replace(/\s+/g, " ").trim();
        if (text) texts.push(text.slice(0, 160));
        node = node.parentElement;
      }
      pushWork(found, seen, url, texts, image ? image.currentSrc || image.src || "" : "");
    });
  }

  function gatherLinks() {
    const found = [];
    const seen = new Set();
    const host = location.hostname;
    let specialized = false;
    // 全平台统一：先扫当前页 DOM，禁止一上来混入网络接口缓存
    if (host.includes("douyin.com")) { gatherDouyinCards(found, seen); specialized = true; }
    if (host.includes("tiktok.com")) { gatherTikTokCards(found, seen); specialized = true; }
    if (host.includes("kuaishou.com") || host.includes("gifshow.com")) {
      gatherKuaishouCards(found, seen);
      specialized = true;
    }
    if (host.includes("youtube.com") || host === "youtu.be") { gatherYouTubeCards(found, seen); specialized = true; }
    if (host.includes("bilibili.com")) { gatherBilibiliCards(found, seen); specialized = true; }
    if (host.includes("xiaohongshu.com") || host.includes("rednote.com")) {
      gatherXiaohongshuCards(found, seen);
      specialized = true;
    }
    if (host === "x.com" || host.includes("twitter.com")) { gatherXCards(found, seen); specialized = true; }
    if (host.includes("instagram.com")) { gatherInstagramCards(found, seen); specialized = true; }
    if (host.includes("facebook.com") || host === "fb.watch") { gatherFacebookCards(found, seen); specialized = true; }
    if (host.includes("weibo.com") || host.includes("weibo.cn")) { gatherWeiboCards(found, seen); specialized = true; }
    if (!specialized) {
      gatherNetwork(found, seen);
      gatherAnchorFallback(found, seen);
    } else if (!found.length) {
      // DOM 一张都没有时，才用「本页」网络缓存兜底（已按 URL 分桶）
      gatherNetwork(found, seen);
    }
    return found.slice(0, 800);
  }

  function pageThemeHint() {
    const params = new URLSearchParams(location.search);
    const keys = ["search_query", "searchKey", "keyword", "q", "query", "wd", "keyword"];
    for (const key of keys) {
      const value = params.get(key);
      if (value && value.trim()) return value.trim().slice(0, 40);
    }
    const path = location.pathname || "";
    const searchPath = path.match(/\/search\/(?:video\/)?([^/?#]+)/);
    if (searchPath) {
      try {
        return decodeURIComponent(searchPath[1]).slice(0, 40);
      } catch (_error) {
        return searchPath[1].slice(0, 40);
      }
    }
    return "";
  }

  function sleep(ms) {
    return new Promise((resolve) => setTimeout(resolve, ms));
  }

  async function loadMore() {
    let last = document.querySelectorAll("a[href], img").length + networkFeeds().length;
    let stable = 0;
    for (let round = 0; round < 14; round += 1) {
      window.scrollBy(0, Math.max(760, window.innerHeight * 0.92));
      await sleep(750);
      const now = document.querySelectorAll("a[href], img").length + networkFeeds().length;
      stable = now === last ? stable + 1 : 0;
      last = now;
      if (stable >= 2) break;
    }
  }

  function ask(type, body) {
    return chrome.runtime.sendMessage({ type, body });
  }

  function ensurePanel() {
    let host = document.getElementById("work-collect-root");
    if (host) return host.shadowRoot;
    host = document.createElement("div");
    host.id = "work-collect-root";
    host.style.cssText = "all:initial;position:fixed;z-index:2147483646;right:18px;bottom:18px;";
    const shadow = host.attachShadow({ mode: "open" });
    shadow.innerHTML = `
      <style>
        :host, * { box-sizing: border-box; }
        .ui {
          font: 13px/1.45 "PingFang SC", "Hiragino Sans GB", "Segoe UI", sans-serif;
          color: #1c1917;
          --bg: #fffaf4;
          --panel: rgba(255, 252, 248, 0.96);
          --line: rgba(28, 25, 23, 0.08);
          --ink: #1c1917;
          --muted: #78716c;
          --accent: #c2410c;
          --accent-soft: #ffedd5;
          --ok: #15803d;
          --bad: #b91c1c;
          --shadow: 0 18px 50px rgba(28, 25, 23, 0.18);
        }
        .dock {
          border: 0;
          border-radius: 999px;
          background: linear-gradient(135deg, #1c1917, #44403c);
          color: #fffaf4;
          padding: 12px 16px;
          cursor: pointer;
          box-shadow: var(--shadow);
          display: inline-flex;
          gap: 8px;
          align-items: center;
        }
        .dock .badge {
          min-width: 20px;
          height: 20px;
          border-radius: 999px;
          background: var(--accent);
          color: #fff;
          font-size: 11px;
          display: inline-grid;
          place-items: center;
          padding: 0 6px;
        }
        .panel {
          display: none;
          width: min(400px, calc(100vw - 24px));
          max-height: min(82vh, 720px);
          background:
            radial-gradient(120% 80% at 100% 0%, rgba(194, 65, 12, 0.10), transparent 55%),
            linear-gradient(180deg, #fffdf9, #fff7ed);
          border: 1px solid var(--line);
          border-radius: 22px;
          box-shadow: var(--shadow);
          overflow: hidden;
          backdrop-filter: blur(10px);
        }
        .panel.open { display: flex; flex-direction: column; }
        header {
          padding: 14px 14px 10px;
          display: flex;
          justify-content: space-between;
          align-items: flex-start;
          gap: 10px;
        }
        .title-wrap { min-width: 0; }
        .eyebrow {
          color: var(--muted);
          font-size: 11px;
          letter-spacing: 0.04em;
          text-transform: uppercase;
        }
        header strong {
          display: block;
          font-size: 16px;
          font-weight: 700;
          margin-top: 2px;
        }
        .live {
          display: inline-flex;
          align-items: center;
          gap: 6px;
          margin-top: 6px;
          color: var(--muted);
          font-size: 12px;
        }
        .dot {
          width: 8px;
          height: 8px;
          border-radius: 50%;
          background: #a8a29e;
        }
        .dot.on { background: var(--ok); box-shadow: 0 0 0 3px rgba(21, 128, 61, 0.15); }
        .dot.off { background: var(--bad); box-shadow: 0 0 0 3px rgba(185, 28, 28, 0.12); }
        .icon-btn, .chip, .btn, .download {
          border: 0;
          cursor: pointer;
          font: inherit;
        }
        .icon-btn {
          width: 32px;
          height: 32px;
          border-radius: 10px;
          background: rgba(28, 25, 23, 0.06);
          color: var(--ink);
        }
        .theme {
          padding: 0 14px 10px;
          display: grid;
          gap: 8px;
        }
        .theme label {
          font-size: 12px;
          color: var(--muted);
        }
        .theme-row {
          display: flex;
          gap: 8px;
        }
        .theme input {
          flex: 1;
          border: 1px solid var(--line);
          border-radius: 12px;
          padding: 10px 12px;
          background: #fff;
          color: var(--ink);
          font: inherit;
          outline: none;
        }
        .theme input:focus {
          border-color: rgba(194, 65, 12, 0.45);
          box-shadow: 0 0 0 3px rgba(194, 65, 12, 0.12);
        }
        .stats {
          display: grid;
          grid-template-columns: repeat(3, 1fr);
          gap: 8px;
          padding: 0 14px 10px;
        }
        .stat {
          background: rgba(255, 255, 255, 0.7);
          border: 1px solid var(--line);
          border-radius: 14px;
          padding: 10px;
        }
        .stat b {
          display: block;
          font-size: 18px;
          font-variant-numeric: tabular-nums;
        }
        .stat span {
          color: var(--muted);
          font-size: 11px;
        }
        .toolbar {
          display: flex;
          flex-wrap: wrap;
          gap: 8px;
          padding: 0 14px 10px;
        }
        .btn {
          border-radius: 999px;
          padding: 8px 12px;
          background: #1c1917;
          color: #fffaf4;
        }
        .btn.secondary {
          background: rgba(28, 25, 23, 0.06);
          color: var(--ink);
        }
        .btn.active {
          background: var(--accent-soft);
          color: var(--accent);
        }
        .status {
          padding: 0 14px 10px;
          color: var(--muted);
          font-size: 12px;
          min-height: 18px;
        }
        .status.warn { color: var(--bad); }
        .status.ok { color: var(--ok); }
        ul {
          list-style: none;
          margin: 0;
          padding: 0 8px 8px;
          overflow: auto;
          flex: 1;
        }
        li {
          display: grid;
          grid-template-columns: 18px 64px 1fr;
          gap: 10px;
          align-items: center;
          padding: 10px;
          border-radius: 16px;
          background: rgba(255, 255, 255, 0.72);
          border: 1px solid transparent;
          margin-bottom: 8px;
        }
        li:hover { border-color: rgba(194, 65, 12, 0.18); }
        li img {
          width: 64px;
          height: 64px;
          object-fit: cover;
          border-radius: 12px;
          background: #e7e5e4;
        }
        .meta { min-width: 0; }
        .meta b {
          display: block;
          white-space: nowrap;
          overflow: hidden;
          text-overflow: ellipsis;
          font-size: 13px;
        }
        .meta .sub, .job {
          color: var(--muted);
          font-size: 11px;
          margin-top: 2px;
        }
        .pill {
          display: inline-flex;
          margin-top: 6px;
          padding: 2px 8px;
          border-radius: 999px;
          background: var(--accent-soft);
          color: var(--accent);
          font-size: 11px;
        }
        .pill.miss {
          background: rgba(28, 25, 23, 0.06);
          color: var(--muted);
        }
        .empty {
          margin: 8px;
          padding: 28px 16px;
          text-align: center;
          color: var(--muted);
          border: 1px dashed rgba(28, 25, 23, 0.14);
          border-radius: 16px;
          background: rgba(255, 255, 255, 0.55);
        }
        footer {
          padding: 12px 14px 14px;
          border-top: 1px solid var(--line);
          background: rgba(255, 255, 255, 0.55);
          display: grid;
          gap: 8px;
        }
        .download {
          width: 100%;
          border-radius: 14px;
          padding: 12px 14px;
          background: linear-gradient(135deg, #c2410c, #9a3412);
          color: #fff7ed;
          font-weight: 650;
        }
        .foot-note {
          text-align: center;
          color: var(--muted);
          font-size: 11px;
        }
      </style>
      <div class="ui">
        <button class="dock" type="button">收集作品 <span class="badge" hidden>0</span></button>
        <section class="panel">
          <header>
            <div class="title-wrap">
              <div class="eyebrow">Work Collect</div>
              <strong>当前页面作品</strong>
              <div class="live"><span class="dot"></span><span class="live-text">检查服务中</span></div>
            </div>
            <button class="icon-btn close" type="button" title="关闭">✕</button>
          </header>
          <div class="theme">
            <label>主题筛选</label>
            <div class="theme-row">
              <input class="theme-input" type="text" placeholder="例如：小狗，可空格/逗号分隔" />
              <button class="btn secondary sync-theme" type="button">同步搜索词</button>
            </div>
          </div>
          <div class="stats">
            <div class="stat"><b class="stat-total">0</b><span>识别</span></div>
            <div class="stat"><b class="stat-hit">0</b><span>命中</span></div>
            <div class="stat"><b class="stat-selected">0</b><span>已选</span></div>
          </div>
          <div class="toolbar">
            <button class="btn collect" type="button">收集这一屏</button>
            <button class="btn secondary refresh-get" type="button" title="清空旧结果并按当前页重新获取">刷新获取</button>
            <button class="btn secondary more" type="button">向下加载</button>
            <button class="btn secondary misses" type="button">显示未命中</button>
            <button class="btn secondary all" type="button">全选</button>
            <button class="btn secondary invert" type="button">反选</button>
            <button class="btn secondary matched-only" type="button">只勾命中</button>
          </div>
          <div class="status"></div>
          <ul></ul>
          <footer>
            <button class="download" type="button">下载所选</button>
            <div class="foot-note">文件保存到桌面「批量下载」</div>
          </footer>
        </section>
      </div>
    `;
    document.documentElement.appendChild(host);
    const panel = shadow.querySelector(".panel");
    const status = shadow.querySelector(".status");
    const list = shadow.querySelector("ul");
    const themeInput = shadow.querySelector(".theme-input");
    const dockBadge = shadow.querySelector(".badge");
    const liveDot = shadow.querySelector(".dot");
    const liveText = shadow.querySelector(".live-text");
    const statTotal = shadow.querySelector(".stat-total");
    const statHit = shadow.querySelector(".stat-hit");
    const statSelected = shadow.querySelector(".stat-selected");
    let items = [];
    let showMisses = false;
    let polling = 0;
    let themeTimer = 0;
    let online = false;

    function setStatus(text, kind) {
      status.textContent = text;
      status.className = "status" + (kind ? " " + kind : "");
    }

    function themeValue() {
      return themeInput.value.trim();
    }

    function visibleItems() {
      if (!themeValue() || showMisses) return items.map((item, index) => ({ item, index }));
      return items.map((item, index) => ({ item, index })).filter((row) => row.item.match !== false);
    }

    function selectedCount() {
      return list.querySelectorAll("input[type=checkbox]:checked").length;
    }

    function paintStats() {
      const matched = items.filter((item) => item.match !== false).length;
      statTotal.textContent = String(items.length);
      statHit.textContent = String(matched);
      statSelected.textContent = String(selectedCount());
      if (items.length) {
        dockBadge.hidden = false;
        dockBadge.textContent = String(items.length);
      } else {
        dockBadge.hidden = true;
      }
    }

    function paintLive() {
      liveDot.className = "dot " + (online ? "on" : "off");
      liveText.textContent = online ? "本机服务已连接" : "本机服务未连接";
    }

    async function checkHealth() {
      const response = await ask("health");
      online = !!(response && response.ok && response.data && response.data.ok);
      paintLive();
      return online;
    }

    function render(next) {
      items = next;
      list.innerHTML = "";
      const rows = visibleItems();
      if (!items.length) {
        const empty = document.createElement("div");
        empty.className = "empty";
        empty.textContent = online
          ? "这一屏还没有可下载作品。可点「向下加载」，或先在平台搜索结果页停留几秒再收集。"
          : "服务未连接，暂时不能识别。先运行「启动收集.command」。";
        list.appendChild(empty);
        paintStats();
        return;
      }
      if (!rows.length) {
        const empty = document.createElement("div");
        empty.className = "empty";
        empty.textContent = "没有标题对上主题。可点「显示未命中」后手动勾选。";
        list.appendChild(empty);
        paintStats();
        return;
      }
      rows.forEach(({ item, index }) => {
        const row = document.createElement("li");
        const box = document.createElement("input");
        box.type = "checkbox";
        box.checked = item.match !== false;
        box.dataset.index = String(index);
        box.addEventListener("change", paintStats);
        const photo = document.createElement("img");
        photo.alt = "";
        if (item.thumb) photo.src = item.thumb;
        const meta = document.createElement("div");
        meta.className = "meta";
        const title = document.createElement("b");
        title.textContent = item.title || "未命名作品";
        const sub = document.createElement("div");
        sub.className = "sub";
        sub.textContent = `${item.platform} · ${item.kind}`;
        const pill = document.createElement("span");
        pill.className = "pill" + (item.match === false ? " miss" : "");
        pill.textContent = item.match === false ? "未命中" : "命中";
        const job = document.createElement("div");
        job.className = "job";
        job.dataset.url = item.url;
        meta.append(title, sub, pill, job);
        row.append(box, photo, meta);
        list.appendChild(row);
      });
      paintStats();
    }

    async function collect() {
      setStatus("正在扫描当前页…");
      await checkHealth();
      const links = gatherLinks();
      const response = await ask("preview", { links, theme: themeValue() });
      if (!response || !response.ok) {
        online = false;
        paintLive();
        setStatus("本机收集服务没连上。先双击「启动收集.command」，再刷新本页。", "warn");
        render([]);
        return;
      }
      online = true;
      paintLive();
      const found = (response.data && response.data.items) || [];
      const dropped = (response.data && response.data.dropped) || 0;
      render(found);
      const matched = found.filter((item) => item.match !== false).length;
      if (!found.length) {
        setStatus(`扫到 ${links.length} 个候选，可下载 0 条（过滤 ${dropped}）。可先向下加载或稍等页面出结果后再收集。`, "warn");
      } else if (themeValue()) {
        setStatus(`共 ${found.length} 条，主题命中 ${matched} 条。下载只提交已勾选。`, "ok");
      } else {
        setStatus(`识别出 ${found.length} 条。填写主题后可自动只勾命中项。`, "ok");
      }
    }

    async function hardRefreshCollect() {
      clearNetworkFeeds();
      items = [];
      render([]);
      paintStats();
      setStatus("已清空旧数据，正在按当前页重新获取…", "ok");
      await collect();
    }

    function selectedUrls() {
      return [...list.querySelectorAll("input[type=checkbox]:checked")]
        .map((box) => items[Number(box.dataset.index)])
        .filter(Boolean)
        .map((item) => item.url);
    }

    function paintJobs(jobs) {
      const byUrl = new Map((jobs || []).map((job) => [job.url, job]));
      list.querySelectorAll(".job").forEach((node) => {
        const job = byUrl.get(node.dataset.url);
        if (!job) return;
        let name = { queued: "排队", running: "下载中", ok: "完成", fail: "失败", skip: "跳过" }[job.state] || job.state;
        let detail = String(job.detail || "");
        if (job.state === "fail" && /超时/.test(detail)) {
          name = "失败";
          detail = "超时未下完，可再点「下载所选」续传";
        } else if (job.state === "ok" && /超时/.test(detail)) {
          name = "完成";
          detail = "文件已保存（进程超时退出，请到桌面「批量下载」核对能否播放）";
        }
        node.textContent = detail ? `${name}：${detail}` : name;
      });
    }

    async function refreshJobs() {
      const response = await ask("jobs");
      if (response && response.ok) paintJobs(response.data.jobs || []);
    }

    let lastHref = location.href;
    setInterval(() => {
      if (location.href === lastHref) return;
      lastHref = location.href;
      if (!panel.classList.contains("open")) {
        clearNetworkFeeds();
        items = [];
        paintStats();
        return;
      }
      setStatus("页面已切换，正在按新页面重新扫描…", "ok");
      hardRefreshCollect();
    }, 700);

    shadow.querySelector(".dock").addEventListener("click", () => {
      panel.classList.add("open");
      shadow.querySelector(".dock").style.display = "none";
      if (!themeInput.value) {
        const hint = pageThemeHint();
        if (hint) themeInput.value = hint;
      }
      hardRefreshCollect();
    });
    shadow.querySelector(".close").addEventListener("click", () => {
      panel.classList.remove("open");
      shadow.querySelector(".dock").style.display = "";
    });
    shadow.querySelector(".collect").addEventListener("click", () => {
      hardRefreshCollect();
    });
    shadow.querySelector(".refresh-get").addEventListener("click", () => {
      hardRefreshCollect();
    });
    shadow.querySelector(".sync-theme").addEventListener("click", () => {
      const hint = pageThemeHint();
      themeInput.value = hint || themeInput.value;
      hardRefreshCollect();
    });
    themeInput.addEventListener("input", () => {
      clearTimeout(themeTimer);
      themeTimer = setTimeout(collect, 280);
    });
    shadow.querySelector(".misses").addEventListener("click", () => {
      showMisses = !showMisses;
      shadow.querySelector(".misses").classList.toggle("active", showMisses);
      shadow.querySelector(".misses").textContent = showMisses ? "只看命中" : "显示未命中";
      render(items);
    });
    shadow.querySelector(".more").addEventListener("click", async () => {
      setStatus("向下加载中，页面不再增长就会停…");
      await loadMore();
      await collect();
    });
    shadow.querySelector(".all").addEventListener("click", () => {
      const boxes = [...list.querySelectorAll("input[type=checkbox]")];
      const next = boxes.some((box) => !box.checked);
      boxes.forEach((box) => { box.checked = next; });
      paintStats();
    });
    shadow.querySelector(".invert").addEventListener("click", () => {
      list.querySelectorAll("input[type=checkbox]").forEach((box) => {
        box.checked = !box.checked;
      });
      paintStats();
    });
    shadow.querySelector(".matched-only").addEventListener("click", () => {
      list.querySelectorAll("input[type=checkbox]").forEach((box) => {
        const item = items[Number(box.dataset.index)];
        box.checked = !!(item && item.match !== false);
      });
      paintStats();
    });
    shadow.querySelector(".download").addEventListener("click", async () => {
      const urls = selectedUrls();
      if (!urls.length) {
        setStatus("先勾选要下载的作品。", "warn");
        return;
      }
      const response = await ask("enqueue", { urls });
      if (!response || !response.ok) {
        setStatus("没能加入本机队列。先运行「启动收集.command」。", "warn");
        return;
      }
      setStatus(`已加入 ${response.data.added} 条，重复跳过 ${response.data.skipped} 条。`, "ok");
      clearInterval(polling);
      polling = setInterval(refreshJobs, 1500);
      refreshJobs();
    });

    const feedObserver = new MutationObserver(() => {
      if (!panel.classList.contains("open")) return;
      clearTimeout(themeTimer);
      themeTimer = setTimeout(collect, 500);
    });
    feedObserver.observe(document.documentElement, {
      attributes: true,
      attributeFilter: ["data-work-collect-feed"],
    });
    checkHealth();
    return shadow;
  }

  chrome.runtime.onMessage.addListener((message) => {
    if (message.type !== "toggle") return;
    const shadow = ensurePanel();
    const panel = shadow.querySelector(".panel");
    const dock = shadow.querySelector(".dock");
    const open = !panel.classList.contains("open");
    panel.classList.toggle("open", open);
    dock.style.display = open ? "none" : "";
    if (open) shadow.querySelector(".collect").click();
  });

  ensurePanel();
}
