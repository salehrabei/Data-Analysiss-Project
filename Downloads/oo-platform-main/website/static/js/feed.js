(function () {
    "use strict";

    var MAX_ITEMS = 500;
    var RECONNECT_BASE_MS = 1000;
    var RECONNECT_MAX_MS = 30000;

    var feedList = document.getElementById("feed-list");
    var feedEmpty = document.getElementById("feed-empty");
    var feedSentinel = document.getElementById("feed-sentinel");
    var feedLoader = document.getElementById("feed-loader");
    var filterToggle = document.getElementById("filter-toggle");
    var filterPanel = document.getElementById("filter-panel");
    var statusDot = document.querySelector(".status-dot");
    var statusText = document.querySelector(".status-text");

    var SAVE_DEBOUNCE_MS = 500;

    var reconnectDelay = RECONNECT_BASE_MS;
    var disabledSources = new Set();
    var loadingMore = false;
    var hasMore = true;
    var saveTimer = null;

    // -- Dropdown --

    filterToggle.addEventListener("click", function () {
        filterPanel.classList.toggle("open");
        filterToggle.classList.toggle("open");
    });

    document.addEventListener("click", function (e) {
        if (!e.target.closest(".filter-dropdown")) {
            filterPanel.classList.remove("open");
            filterToggle.classList.remove("open");
        }
    });

    // -- Status --

    function setStatus(state) {
        statusDot.className = "status-dot " + state;
        var labels = { connected: "Connected", disconnected: "Disconnected", connecting: "Connecting\u2026" };
        statusText.textContent = labels[state] || state;
    }

    // -- Formatting --

    function formatTime(iso) {
        var d = new Date(iso);
        return d.toLocaleString(undefined, {
            month: "short", day: "numeric",
            hour: "2-digit", minute: "2-digit",
        });
    }

    function truncate(text, max) {
        if (!text || text.length <= max) return text || "";
        return text.slice(0, max) + "\u2026";
    }

    // -- Source filter --

    function isSourceActive(source) {
        return !disabledSources.has(source);
    }

    function applyFilter() {
        var cards = feedList.querySelectorAll(".news-card");
        var visibleCount = 0;
        cards.forEach(function (card) {
            var visible = isSourceActive(card.getAttribute("data-source"));
            card.style.display = visible ? "" : "none";
            if (visible) visibleCount++;
        });
        feedEmpty.style.display = visibleCount === 0 && cards.length === 0 ? "" : "none";
    }

    function savePreferences() {
        clearTimeout(saveTimer);
        saveTimer = setTimeout(function () {
            fetch("/api/session/preferences", {
                method: "PATCH",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ disabled_sources: Array.from(disabledSources) }),
            }).catch(function (err) { console.error("Failed to save preferences:", err); });
        }, SAVE_DEBOUNCE_MS);
    }

    function renderFilterPanel(sources) {
        if (!sources || !sources.length) return;

        sources.forEach(function (src) {
            var row = document.createElement("label");
            row.className = "filter-row";

            var name = document.createElement("span");
            name.className = "filter-name";
            name.textContent = src;

            var toggle = document.createElement("div");
            toggle.className = disabledSources.has(src) ? "ios-toggle" : "ios-toggle active";
            toggle.setAttribute("data-source", src);

            var knob = document.createElement("div");
            knob.className = "ios-toggle-knob";
            toggle.appendChild(knob);

            toggle.addEventListener("click", function () {
                if (toggle.classList.contains("active")) {
                    toggle.classList.remove("active");
                    disabledSources.add(src);
                } else {
                    toggle.classList.add("active");
                    disabledSources.delete(src);
                }
                applyFilter();
                savePreferences();
            });

            row.appendChild(name);
            row.appendChild(toggle);
            filterPanel.appendChild(row);
        });
    }

    function loadSources() {
        fetch("/api/sources")
            .then(function (r) { return r.json(); })
            .then(function (data) { renderFilterPanel(data.sources); })
            .catch(function (err) { console.error("Failed to load sources:", err); });
    }

    // -- Card creation --

    function createCard(item) {
        var card = document.createElement("article");
        card.className = "news-card";
        card.setAttribute("data-id", item.id);
        card.setAttribute("data-source", item.source || "");
        card.setAttribute("data-timestamp", item.timestamp || "");

        if (!isSourceActive(item.source)) {
            card.style.display = "none";
        }

        var header = document.createElement("div");
        header.className = "news-card-header";

        var source = document.createElement("span");
        source.className = "news-source";
        source.textContent = item.source || item.source_id || "Unknown";

        var time = document.createElement("time");
        time.className = "news-time";
        time.textContent = formatTime(item.timestamp);

        header.appendChild(source);
        header.appendChild(time);

        var body = document.createElement("p");
        body.className = "news-body";
        body.textContent = truncate(item.text_content, 600);

        card.appendChild(header);
        card.appendChild(body);

        if (item.entity_tags && item.entity_tags.length) {
            var tags = document.createElement("div");
            tags.className = "news-tags";
            item.entity_tags.forEach(function (tag) {
                var span = document.createElement("span");
                span.className = "news-tag";
                span.textContent = tag.name;
                tags.appendChild(span);
            });
            card.appendChild(tags);
        }

        if (item.reference_urls && item.reference_urls.length) {
            var links = document.createElement("div");
            links.className = "news-links";
            item.reference_urls.forEach(function (url) {
                var a = document.createElement("a");
                a.href = url;
                a.target = "_blank";
                a.rel = "noopener noreferrer";
                try { a.textContent = new URL(url).hostname; } catch (e) { a.textContent = url; }
                links.appendChild(a);
            });
            card.appendChild(links);
        }

        return card;
    }

    // -- Pagination --

    function getOldestTimestamp() {
        var cards = feedList.querySelectorAll(".news-card");
        if (cards.length === 0) return null;
        return cards[cards.length - 1].getAttribute("data-timestamp");
    }

    function loadPage(before) {
        if (loadingMore || !hasMore) return;
        loadingMore = true;
        feedLoader.classList.add("visible");

        var url = "/api/news";
        if (before) url += "?before=" + encodeURIComponent(before);

        fetch(url)
            .then(function (r) { return r.json(); })
            .then(function (data) {
                if (data.items && data.items.length) {
                    feedEmpty.style.display = "none";
                    data.items.forEach(function (item) {
                        if (feedList.querySelector('[data-id="' + item.id + '"]')) return;
                        feedList.appendChild(createCard(item));
                    });
                }
                hasMore = data.has_more;
                if (!hasMore) {
                    feedSentinel.style.display = "none";
                }
            })
            .catch(function (err) { console.error("Failed to load news:", err); })
            .finally(function () {
                loadingMore = false;
                feedLoader.classList.remove("visible");
            });
    }

    // -- Infinite scroll observer --

    var observer = new IntersectionObserver(function (entries) {
        if (entries[0].isIntersecting && !loadingMore && hasMore) {
            loadPage(getOldestTimestamp());
        }
    }, { rootMargin: "200px" });

    observer.observe(feedSentinel);

    // -- Live updates (prepend new items) --

    function addItems(items) {
        if (!items || !items.length) return;
        feedEmpty.style.display = "none";
        items.forEach(function (item) {
            if (feedList.querySelector('[data-id="' + item.id + '"]')) return;
            var card = createCard(item);
            card.classList.add("news-card-enter");
            feedList.prepend(card);
        });
        while (feedList.children.length > MAX_ITEMS) {
            feedList.removeChild(feedList.lastChild);
        }
    }

    // -- WebSocket --

    function connectWS() {
        setStatus("connecting");
        var proto = location.protocol === "https:" ? "wss:" : "ws:";
        var ws = new WebSocket(proto + "//" + location.host + "/ws/feed");

        ws.onopen = function () {
            setStatus("connected");
            reconnectDelay = RECONNECT_BASE_MS;
        };

        ws.onmessage = function (event) {
            try {
                var msg = JSON.parse(event.data);
                if (msg.type === "new_items") {
                    addItems(msg.items);
                }
            } catch (e) {
                console.error("Bad WS message:", e);
            }
        };

        ws.onclose = function () {
            setStatus("disconnected");
            setTimeout(function () {
                reconnectDelay = Math.min(reconnectDelay * 2, RECONNECT_MAX_MS);
                connectWS();
            }, reconnectDelay);
        };

        ws.onerror = function () { ws.close(); };
    }

    // -- Scroll to top --

    var scrollBtn = document.getElementById("scroll-top");

    window.addEventListener("scroll", function () {
        if (window.scrollY > 400) {
            scrollBtn.classList.add("visible");
        } else {
            scrollBtn.classList.remove("visible");
        }
    });

    scrollBtn.addEventListener("click", function () {
        window.scrollTo({ top: 0, behavior: "smooth" });
    });

    // -- Init --

    fetch("/api/session/preferences")
        .then(function (r) { return r.json(); })
        .then(function (prefs) {
            (prefs.disabled_sources || []).forEach(function (s) { disabledSources.add(s); });
        })
        .catch(function (err) { console.error("Failed to load preferences:", err); })
        .finally(function () {
            loadSources();
            loadPage(null);
            connectWS();
        });
})();
