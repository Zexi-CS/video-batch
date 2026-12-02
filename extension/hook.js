(() => {
  if (globalThis.__workCollectHook) return;
  globalThis.__workCollectHook = true;
  const KEY = "__workCollectFeedV1";

  const pageKey = () => String(location.origin + location.pathname + location.search);

  const store = () => {
    try {
      const raw = JSON.parse(sessionStorage.getItem(KEY) || "{}");
      if (Array.isArray(raw)) return { page: "", items: raw };
      return {
        page: String(raw.page || ""),
        items: Array.isArray(raw.items) ? raw.items : [],
      };
    } catch (_error) {
      return { page: "", items: [] };
    }
  };

  const save = (items) => {
    if (!items.length) return;
    const current = pageKey();
    const prev = store();
    // 换页立刻丢弃旧桶，禁止跨页面串数据
    const merged = prev.page === current ? prev.items.slice() : [];
    const seen = new Set(merged.map((item) => item.url));
    items.forEach((item) => {
      if (!item || !item.url || seen.has(item.url)) return;
      seen.add(item.url);
      merged.push(item);
    });
    try {
      sessionStorage.setItem(KEY, JSON.stringify({ page: current, items: merged.slice(-400) }));
    } catch (_error) {
      /* ignore */
    }
    try {
      document.documentElement.setAttribute("data-work-collect-feed", `${current}#${merged.length}`);
    } catch (_error) {
      /* ignore */
    }
  };

  let lastPage = pageKey();
  const dropIfPageChanged = () => {
    const current = pageKey();
    if (current === lastPage) return;
    lastPage = current;
    try {
      sessionStorage.removeItem(KEY);
    } catch (_error) {
      /* ignore */
    }
  };
  window.addEventListener("popstate", dropIfPageChanged);
  window.addEventListener("hashchange", dropIfPageChanged);
  const rawPush = history.pushState;
  const rawReplace = history.replaceState;
  history.pushState = function (...args) {
    const result = rawPush.apply(this, args);
    dropIfPageChanged();
    return result;
  };
  history.replaceState = function (...args) {
    const result = rawReplace.apply(this, args);
    dropIfPageChanged();
    return result;
  };
  setInterval(dropIfPageChanged, 800);

  const text = (value) => String(value || "").replace(/\s+/g, " ").trim().slice(0, 160);
  const thumb = (value) => {
    const raw = String(value || "");
    return raw.startsWith("https://") && raw.length < 800 ? raw : "";
  };

  function push(bucket, url, title, cover, extras) {
    if (!url) return;
    const titles = [title, ...(extras || [])].map(text).filter(Boolean);
    bucket.push({
      url,
      title: titles[0] || "",
      texts: titles.slice(0, 6),
      thumb: thumb(cover),
      source: "network",
    });
  }

  function walk(node, bucket, depth) {
    if (!node || depth > 14) return;
    if (Array.isArray(node)) {
      node.forEach((item) => walk(item, bucket, depth + 1));
      return;
    }
    if (typeof node !== "object") return;

    const host = String(location.hostname || "");

    const photo = node.photo;
    if (host.includes("kuaishou.com") && photo && typeof photo === "object" && (photo.id || photo.photoId)) {
      const id = String(photo.id || photo.photoId);
      if (/^[0-9A-Za-z_-]{4,}$/.test(id)) {
        push(
          bucket,
          `https://www.kuaishou.com/short-video/${id}`,
          photo.caption || photo.originCaption || photo.title,
          photo.coverUrl || photo.cover,
          [node.author && (node.author.name || node.author.userName)],
        );
      }
    }

    const awemeId = node.aweme_id || node.awemeId || node.group_id || node.groupId;
    if (host.includes("douyin.com") && awemeId && /^\d{10,}$/.test(String(awemeId))) {
      const desc = node.desc || node.description || node.title || (node.share_info && node.share_info.share_title);
      const cover = (node.video && node.video.cover && (node.video.cover.url_list || [])[0])
        || (node.video && node.video.origin_cover && (node.video.origin_cover.url_list || [])[0])
        || node.cover;
      push(bucket, `https://www.douyin.com/video/${awemeId}`, desc, cover);
    }

    const bvid = node.bvid || node.bv_id || node.BvId;
    if (host.includes("bilibili.com") && bvid && /^BV[0-9A-Za-z]{10}$/i.test(String(bvid))) {
      const id = String(bvid);
      const fixed = "BV" + id.slice(2);
      push(bucket, `https://www.bilibili.com/video/${fixed}`, node.title || node.tname, node.pic || node.cover);
    }
    const noteId = node.note_id || node.noteId;
    if (
      (host.includes("xiaohongshu.com") || host.includes("rednote.com"))
      && noteId
      && /^[0-9a-f]{16,}$/i.test(String(noteId))
      && /[a-f]/i.test(String(noteId))
    ) {
      push(
        bucket,
        `https://www.xiaohongshu.com/explore/${noteId}`,
        node.display_title || node.title || node.desc,
        (node.cover && (node.cover.url || node.cover.url_default)) || node.cover_url,
      );
    }

    if (host.includes("tiktok.com")) {
      const videoId = node.videoId || node.video_id || node.id;
      if (typeof videoId === "string" && /^\d{8,}$/.test(videoId)) {
        const unique = (node.author && (node.author.uniqueId || node.author.unique_id)) || "user";
        push(bucket, `https://www.tiktok.com/@${unique}/video/${videoId}`, node.desc || node.title, node.cover);
      }
    }

    if ((host === "x.com" || host.includes("twitter.com")) && node.id_str && node.full_text) {
      const user = (node.user && (node.user.screen_name || node.user.username))
        || (node.core && node.core.user_results && node.core.user_results.result && node.core.user_results.result.legacy && node.core.user_results.result.legacy.screen_name)
        || "i";
      push(bucket, `https://x.com/${user}/status/${node.id_str}`, node.full_text, "");
    }

    if (host.includes("instagram.com") && node.code && (node.media_type != null || node.product_type) && /^[A-Za-z0-9_-]+$/.test(String(node.code))) {
      const kind = String(node.product_type || "").includes("clips") || node.media_type === 2 ? "reel" : "p";
      push(bucket, `https://www.instagram.com/${kind}/${node.code}`, node.caption && node.caption.text, node.image_versions2 && node.image_versions2.candidates && node.image_versions2.candidates[0] && node.image_versions2.candidates[0].url);
    }

    Object.keys(node).forEach((key) => {
      const value = node[key];
      if (value && typeof value === "object") walk(value, bucket, depth + 1);
    });
  }

  function ingest(payload) {
    const bucket = [];
    try {
      walk(payload, bucket, 0);
    } catch (_error) {
      return;
    }
    save(bucket);
  }

  const interesting = /graphql|search|feed|photo|aweme|item_list|api\/|rest\/v|x\/web-interface|note|twitter|graphql\/query|instagram|facebook|weibo|bilivideo|tiktok/i;

  const rawFetch = window.fetch;
  if (typeof rawFetch === "function") {
    window.fetch = async function (...args) {
      const response = await rawFetch.apply(this, args);
      try {
        const request = args[0];
        const url = String((request && request.url) || request || "");
        if (interesting.test(url)) {
          response.clone().json().then(ingest).catch(() => {});
        }
      } catch (_error) {
        /* ignore */
      }
      return response;
    };
  }

  const rawOpen = XMLHttpRequest.prototype.open;
  const rawSend = XMLHttpRequest.prototype.send;
  XMLHttpRequest.prototype.open = function (method, url, ...rest) {
    this.__workCollectUrl = String(url || "");
    return rawOpen.call(this, method, url, ...rest);
  };
  XMLHttpRequest.prototype.send = function (...args) {
    this.addEventListener("load", function () {
      try {
        if (!interesting.test(this.__workCollectUrl || "")) return;
        if (!this.responseText) return;
        ingest(JSON.parse(this.responseText));
      } catch (_error) {
        /* ignore */
      }
    });
    return rawSend.apply(this, args);
  };
})();
