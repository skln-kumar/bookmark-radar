/* Link Radar — renders the bookmark list and the radar finds from JSON. */
(function () {
  "use strict";

  var state = { query: "", cat: "All", sort: "topic", topic: "All", radarAll: false, radarOnly: false };
  var data = null;
  var findingsData = null;
  var RADAR_PREVIEW = 9;
  var MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

  function $(id) { return document.getElementById(id); }

  function esc(s) {
    return String(s == null ? "" : s)
      .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;").replace(/'/g, "&#39;");
  }

  function favicon(domain) {
    return "https://icons.duckduckgo.com/ip3/" + encodeURIComponent(domain) + ".ico";
  }

  function fmtDate(iso) {
    var m = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso || "");
    if (!m) return iso || "";
    return parseInt(m[3], 10) + " " + MONTHS[parseInt(m[2], 10) - 1] + " " + m[1];
  }

  function domainOf(u) {
    try { return new URL(u).hostname.replace(/^www\./, ""); } catch (e) { return ""; }
  }

  function chipHTML(attr, value, label, count, active) {
    return '<button class="chip" type="button" data-' + attr + '="' + esc(value) + '" aria-pressed="' + active + '">' +
      esc(label) + " <b>" + count + "</b></button>";
  }

  function cardHTML(b) {
    var tags = (b.tags || []).slice(0, 3).map(function (t) {
      return '<span class="tag">' + esc(t) + "</span>";
    }).join("");
    var badge = b.radar ? '<span class="badge radar">Radar</span>' : "";
    return (
      '<a class="card" href="' + esc(b.url) + '" target="_blank" rel="noopener" title="' + esc(b.title) + '">' +
        '<div class="card-top">' +
          '<img class="fav" src="' + favicon(b.domain) + '" alt="" loading="lazy" onerror="this.style.visibility=\'hidden\'">' +
          '<span class="domain">' + esc(b.domain) + "</span>" +
          badge +
        "</div>" +
        "<h3>" + esc(b.title) + "</h3>" +
        "<p>" + esc(b.desc) + "</p>" +
        '<div class="card-foot">' + tags + '<span class="cat-pill">' + esc(b.cat) + "</span></div>" +
      "</a>"
    );
  }

  function catOrder(cat) {
    if (!data || !data.categories) return 999;
    for (var i = 0; i < data.categories.length; i++) {
      if (data.categories[i].name === cat) return i;
    }
    return 999;
  }

  function filteredBookmarks() {
    var q = state.query.trim().toLowerCase();
    var words = q ? q.split(/\s+/) : [];
    var list = data.bookmarks.filter(function (b) {
      if (state.cat !== "All" && b.cat !== state.cat) return false;
      if (state.radarOnly && !b.radar) return false;
      if (!words.length) return true;
      var hay = [b.title, b.desc, b.domain, b.cat, (b.tags || []).join(" ")].join(" ").toLowerCase();
      return words.every(function (w) { return hay.indexOf(w) !== -1; });
    });
    if (state.sort === "az") {
      list.sort(function (a, b) { return a.title.localeCompare(b.title); });
    } else if (state.sort === "za") {
      list.sort(function (a, b) { return b.title.localeCompare(a.title); });
    } else if (state.sort === "new") {
      list.sort(function (a, b) {
        return (b.found || "").localeCompare(a.found || "") || a.title.localeCompare(b.title);
      });
    } else {
      list.sort(function (a, b) {
        var c = catOrder(a.cat) - catOrder(b.cat);
        return c !== 0 ? c : a.title.localeCompare(b.title);
      });
    }
    return list;
  }

  function renderBookmarks() {
    var list = filteredBookmarks();
    $("grid").innerHTML = list.map(cardHTML).join("");
    $("empty").hidden = list.length !== 0;
    $("result-count").textContent =
      "Showing " + list.length + " of " + data.count + " links" +
      (state.cat !== "All" ? " in " + state.cat : "") +
      (state.query.trim() ? ' for "' + state.query.trim() + '"' : "");
  }

  function renderCatChips() {
    var all = data.categories.reduce(function (n, c) { return n + c.count; }, 0);
    var radarCount = data.bookmarks.filter(function (b) { return b.radar; }).length;
    var html = chipHTML("cat", "All", "All", all, state.cat === "All" && !state.radarOnly);
    html += '<button class="chip chip-radar" type="button" data-radar-only="1" aria-pressed="' + state.radarOnly + '">Radar only <b>' + radarCount + "</b></button>";
    html += data.categories.map(function (c) {
      return chipHTML("cat", c.name, c.name, c.count, state.cat === c.name && !state.radarOnly);
    }).join("");
    $("cat-chips").innerHTML = html;
  }

  function findCardHTML(f) {
    var badge;
    var meta;
    if (f.source === "Hacker News") {
      badge = '<span class="badge hn">Hacker News</span>';
      meta = "<span>▲ " + (f.points || 0) + " points</span><span>💬 " + (f.comments || 0) + " comments</span>";
    } else if (f.source === "Dev.to") {
      badge = '<span class="badge dev">Dev.to</span>';
      meta = "<span>♥ " + (f.reactions || 0) + " reactions</span>";
    } else {
      badge = '<span class="badge gh">GitHub</span>';
      meta = "<span>★ " + Number(f.stars || 0).toLocaleString() + " stars</span>";
    }
    var desc = (f.desc || "Found on " + f.source + ".").replace(/\.$/, "") + ".";
    return (
      '<a class="card find" href="' + esc(f.url) + '" target="_blank" rel="noopener" title="' + esc(f.title) + '">' +
        '<div class="card-top">' +
          '<img class="fav" src="' + favicon(domainOf(f.url)) + '" alt="" loading="lazy" onerror="this.style.visibility=\'hidden\'">' +
          '<span class="domain">' + esc(domainOf(f.url)) + "</span>" + badge +
        "</div>" +
        '<span class="topic">' + esc(f.topic) + "</span>" +
        "<h3>" + esc(f.title) + "</h3>" +
        "<p>" + esc(desc) + "</p>" +
        '<div class="find-meta">' + meta +
          "<span>found " + esc(fmtDate(f.found)) + '</span><span class="go">Open ↗</span></div>' +
      "</a>"
    );
  }

  function renderFindings() {
    var all = findingsData.findings || [];
    var topics = [];
    all.forEach(function (f) {
      if (topics.indexOf(f.topic) === -1) topics.push(f.topic);
    });
    var html = chipHTML("topic", "All", "All", all.length, state.topic === "All");
    html += topics.map(function (t) {
      var n = all.filter(function (f) { return f.topic === t; }).length;
      return chipHTML("topic", t, t, n, state.topic === t);
    }).join("");
    $("radar-chips").innerHTML = html;

    var list = all.filter(function (f) {
      return state.topic === "All" || f.topic === state.topic;
    }).sort(function (a, b) {
      return (b.found || "").localeCompare(a.found || "") ||
        ((b.points || b.stars || 0) - (a.points || a.stars || 0));
    });

    var showAll = state.topic !== "All" || state.radarAll;
    var visible = showAll ? list : list.slice(0, RADAR_PREVIEW);
    $("radar-grid").innerHTML = visible.map(findCardHTML).join("");
    $("radar-empty").hidden = list.length !== 0;

    var more = $("radar-more");
    more.hidden = state.topic !== "All" || list.length <= RADAR_PREVIEW;
    more.textContent = state.radarAll ? "Show fewer" : "Show all " + list.length + " radar finds";
  }

  function bind() {
    $("search").addEventListener("input", function (e) {
      state.query = e.target.value;
      renderBookmarks();
    });
    $("sort").addEventListener("change", function (e) {
      state.sort = e.target.value;
      renderBookmarks();
    });
    $("cat-chips").addEventListener("click", function (e) {
      var radarBtn = e.target.closest("[data-radar-only]");
      if (radarBtn) {
        state.radarOnly = !state.radarOnly;
        renderCatChips();
        renderBookmarks();
        return;
      }
      var btn = e.target.closest("[data-cat]");
      if (!btn) return;
      state.cat = btn.getAttribute("data-cat");
      state.radarOnly = false;
      renderCatChips();
      renderBookmarks();
    });
    $("radar-chips").addEventListener("click", function (e) {
      var btn = e.target.closest("[data-topic]");
      if (!btn) return;
      state.topic = btn.getAttribute("data-topic");
      state.radarAll = false;
      renderFindings();
    });
    $("radar-more").addEventListener("click", function () {
      state.radarAll = !state.radarAll;
      renderFindings();
    });
    document.addEventListener("keydown", function (e) {
      var tag = (e.target.tagName || "").toLowerCase();
      if (e.key === "/" && tag !== "input" && tag !== "textarea" && tag !== "select") {
        e.preventDefault();
        $("search").focus();
      }
      if (e.key === "Escape" && document.activeElement === $("search")) {
        $("search").value = "";
        state.query = "";
        renderBookmarks();
        $("search").blur();
      }
    });
  }

  function init() {
    bind();
    Promise.all([
      fetch("data/bookmarks.json", { cache: "no-cache" }).then(function (r) { return r.json(); }),
      fetch("data/findings.json", { cache: "no-cache" }).then(function (r) { return r.json(); }).catch(function () { return { findings: [] }; })
    ]).then(function (res) {
      data = res[0];
      findingsData = res[1];
      $("stat-links").textContent = data.count;
      $("stat-cats").textContent = data.categories.length;
      $("stat-finds").textContent = (findingsData.findings || []).length;
      var newest = [findingsData.updated || "", data.generated || ""].sort().pop();
      $("stat-updated").textContent = newest ? fmtDate(newest) : "—";
      var run = findingsData.last_run || {};
      var status = $("radar-status");
      if (status) {
        if (run.date) {
          var n = run.added || 0;
          status.textContent = "Last radar run: " + fmtDate(run.date) + " · " + n + (n === 1 ? " new find" : " new finds") + " added";
        } else {
          status.textContent = "No radar run yet.";
        }
      }
      renderCatChips();
      renderBookmarks();
      renderFindings();
    }).catch(function (err) {
      $("grid").innerHTML = '<p class="empty">Could not load the bookmark data. ' + esc(err && err.message) + "</p>";
    });
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
