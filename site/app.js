/* Link Radar — renders bookmarks and radar findings from JSON. */
(function () {
  "use strict";

  var state = { query: "", cat: "All", sort: "topic", topic: "All" };
  var data = null;
  var findingsData = null;

  function $(id) { return document.getElementById(id); }

  function esc(s) {
    return String(s == null ? "" : s)
      .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;").replace(/'/g, "&#39;");
  }

  function favicon(domain) {
    return "https://icons.duckduckgo.com/ip3/" + encodeURIComponent(domain) + ".ico";
  }

  function sourceBadge(sources) {
    var list = (sources || []).map(function (s) { return s.toLowerCase(); });
    if (list.indexOf("brave") !== -1 && list.indexOf("vivaldi") !== -1) {
      return '<span class="badge brave">Both</span>';
    }
    if (list.indexOf("brave") !== -1) return '<span class="badge brave">Brave</span>';
    if (list.indexOf("vivaldi") !== -1) return '<span class="badge vivaldi">Vivaldi</span>';
    return "";
  }

  function cardHTML(b) {
    var tags = (b.tags || []).slice(0, 3).map(function (t) {
      return '<span class="tag">' + esc(t) + "</span>";
    }).join("");
    return (
      '<a class="card" href="' + esc(b.url) + '" target="_blank" rel="noopener">' +
        '<div class="card-top">' +
          '<img class="fav" src="' + favicon(b.domain) + '" alt="" loading="lazy" onerror="this.style.visibility=\'hidden\'">' +
          '<span class="domain">' + esc(b.domain) + "</span>" +
          sourceBadge(b.sources) +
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
      if (!words.length) return true;
      var hay = [b.title, b.desc, b.domain, b.cat, (b.tags || []).join(" ")].join(" ").toLowerCase();
      return words.every(function (w) { return hay.indexOf(w) !== -1; });
    });
    if (state.sort === "az") {
      list.sort(function (a, b) { return a.title.localeCompare(b.title); });
    } else if (state.sort === "za") {
      list.sort(function (a, b) { return b.title.localeCompare(a.title); });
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
    var html = '<button class="chip" role="tab" data-cat="All" aria-selected="' + (state.cat === "All") + '">All <b>' + all + "</b></button>";
    html += data.categories.map(function (c) {
      return '<button class="chip" role="tab" data-cat="' + esc(c.name) + '" aria-selected="' + (state.cat === c.name) + '">' +
        esc(c.name) + " <b>" + c.count + "</b></button>";
    }).join("");
    $("cat-chips").innerHTML = html;
  }

  function renderFindings() {
    var all = findingsData.findings || [];
    var topics = [];
    all.forEach(function (f) {
      if (topics.indexOf(f.topic) === -1) topics.push(f.topic);
    });
    var html = '<button class="chip" role="tab" data-topic="All" aria-selected="' + (state.topic === "All") + '">All <b>' + all.length + "</b></button>";
    html += topics.map(function (t) {
      var n = all.filter(function (f) { return f.topic === t; }).length;
      return '<button class="chip" role="tab" data-topic="' + esc(t) + '" aria-selected="' + (state.topic === t) + '">' +
        esc(t) + " <b>" + n + "</b></button>";
    }).join("");
    $("radar-chips").innerHTML = html;

    var list = all.filter(function (f) {
      return state.topic === "All" || f.topic === state.topic;
    }).sort(function (a, b) {
      return (b.found || "").localeCompare(a.found || "") || (b.score || 0) - (a.score || 0);
    });

    $("radar-grid").innerHTML = list.map(function (f) {
      var isHN = f.source === "Hacker News";
      var badge = isHN ? '<span class="badge hn">Hacker News</span>' : '<span class="badge gh">GitHub</span>';
      var meta = isHN
        ? "<span>▲ " + (f.points || 0) + " points</span><span>💬 " + (f.comments || 0) + " comments</span>"
        : "<span>★ " + Number(f.stars || 0).toLocaleString() + " stars</span>";
      var desc = isHN
        ? "Trending discussion on Hacker News, found while scanning for " + f.topic + "."
        : (f.repo_desc || "Open-source project on GitHub.").replace(/\.$/, "") + ".";
      return (
        '<a class="card find" href="' + esc(f.url) + '" target="_blank" rel="noopener">' +
          '<div class="card-top">' +
            '<img class="fav" src="' + favicon(domainOf(f.url)) + '" alt="" loading="lazy" onerror="this.style.visibility=\'hidden\'">' +
            '<span class="domain">' + esc(domainOf(f.url)) + "</span>" + badge +
          "</div>" +
          '<span class="topic">' + esc(f.topic) + "</span>" +
          "<h3>" + esc(f.title) + "</h3>" +
          "<p>" + esc(desc) + "</p>" +
          '<div class="find-meta">' + meta + '<span>found ' + esc(f.found) + '</span><span class="go">Open ↗</span></div>' +
        "</a>"
      );
    }).join("");
    $("radar-empty").hidden = list.length !== 0;
  }

  function domainOf(u) {
    try { return new URL(u).hostname.replace(/^www\./, ""); } catch (e) { return ""; }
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
      var btn = e.target.closest("[data-cat]");
      if (!btn) return;
      state.cat = btn.getAttribute("data-cat");
      renderCatChips();
      renderBookmarks();
    });
    $("radar-chips").addEventListener("click", function (e) {
      var btn = e.target.closest("[data-topic]");
      if (!btn) return;
      state.topic = btn.getAttribute("data-topic");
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
      $("stat-updated").textContent = (findingsData.updated || data.generated || "").slice(5) || "—";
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
