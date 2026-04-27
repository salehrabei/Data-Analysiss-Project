(function () {
    "use strict";

    var searchInput = document.getElementById("search-input");
    var searchBtn = document.getElementById("search-btn");
    var searchStatus = document.getElementById("search-status");
    var searchEmpty = document.getElementById("search-empty");
    var fuzzySection = document.getElementById("fuzzy-section");
    var fuzzyList = document.getElementById("fuzzy-list");
    var fuzzyCount = document.getElementById("fuzzy-count");
    var semanticSection = document.getElementById("semantic-section");
    var semanticList = document.getElementById("semantic-list");
    var semanticCount = document.getElementById("semantic-count");
    var scrollBtn = document.getElementById("scroll-top");

    var searchTypePills = document.getElementById("search-type-pills");
    var timeTypePills = document.getElementById("time-type-pills");
    var editPills = document.getElementById("edit-pills");
    var timeValueRow = document.getElementById("time-value-row");
    var timeValueLabel = document.getElementById("time-value-label");
    var timeValueInput = document.getElementById("time-value-input");
    var sinceGroup = document.getElementById("since-group");
    var sinceInput = document.getElementById("since-input");
    var nResultsInput = document.getElementById("n-results");

    var currentSearchType = "both";
    var currentTimeType = "none";
    var currentMaxEdits = 1;

    function initPillGroup(container, onChange) {
        container.addEventListener("click", function (e) {
            var pill = e.target.closest(".pill");
            if (!pill) return;
            container.querySelectorAll(".pill").forEach(function (p) {
                p.classList.remove("active");
            });
            pill.classList.add("active");
            if (onChange) onChange(pill.getAttribute("data-value"));
        });
    }

    initPillGroup(searchTypePills, function (val) { currentSearchType = val; });
    initPillGroup(editPills, function (val) { currentMaxEdits = parseInt(val, 10); });
    initPillGroup(timeTypePills, function (val) {
        currentTimeType = val;
        if (val === "none") {
            timeValueRow.style.display = "none";
        } else if (val === "since") {
            timeValueRow.style.display = "flex";
            sinceGroup.style.display = "";
            timeValueInput.parentElement.style.display = "none";
        } else {
            timeValueRow.style.display = "flex";
            sinceGroup.style.display = "none";
            timeValueInput.parentElement.style.display = "";
            timeValueLabel.textContent = val === "last_n_hours" ? "Hours" : "Days";
            timeValueInput.value = val === "last_n_hours" ? "24" : "7";
        }
    });

    function formatTime(ts) {
        if (!ts) return "";
        var d = typeof ts === "number" ? new Date(ts * 1000) : new Date(ts);
        if (isNaN(d.getTime())) return String(ts);
        return d.toLocaleString(undefined, {
            month: "short", day: "numeric",
            hour: "2-digit", minute: "2-digit",
        });
    }

    function truncate(text, max) {
        if (!text || text.length <= max) return text || "";
        return text.slice(0, max) + "\u2026";
    }

    function createFuzzyCard(item) {
        var card = document.createElement("article");
        card.className = "result-card";

        var header = document.createElement("div");
        header.className = "result-card-header";

        var source = document.createElement("span");
        source.className = "result-source";
        source.textContent = item.source || "Unknown";

        var meta = document.createElement("div");
        meta.className = "result-meta";

        var time = document.createElement("time");
        time.className = "result-time";
        time.textContent = formatTime(item.timestamp);
        meta.appendChild(time);

        header.appendChild(source);
        header.appendChild(meta);

        var body = document.createElement("p");
        body.className = "result-body";
        body.textContent = truncate(item.text_content, 800);

        card.appendChild(header);
        card.appendChild(body);

        if (item.reference_urls && item.reference_urls.length) {
            var links = document.createElement("div");
            links.className = "result-links";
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

    function createSemanticCard(item) {
        var card = document.createElement("article");
        card.className = "result-card";

        var header = document.createElement("div");
        header.className = "result-card-header";

        var source = document.createElement("span");
        source.className = "result-source";
        source.textContent = item.source || "Unknown";

        var meta = document.createElement("div");
        meta.className = "result-meta";

        var time = document.createElement("time");
        time.className = "result-time";
        time.textContent = formatTime(item.timestamp);
        meta.appendChild(time);

        if (item.similarity != null) {
            var sim = document.createElement("span");
            sim.className = "result-similarity";
            sim.textContent = item.similarity.toFixed(1) + "% match";
            meta.appendChild(sim);
        }

        header.appendChild(source);
        header.appendChild(meta);

        var body = document.createElement("p");
        body.className = "result-body";
        body.textContent = truncate(item.document, 800);

        card.appendChild(header);
        card.appendChild(body);
        return card;
    }

    function clearResults() {
        fuzzyList.innerHTML = "";
        semanticList.innerHTML = "";
        fuzzySection.style.display = "none";
        semanticSection.style.display = "none";
        searchEmpty.style.display = "none";
    }

    function buildTimeFilter() {
        if (currentTimeType === "none") return null;
        if (currentTimeType === "since") {
            var val = sinceInput.value;
            if (!val) return null;
            return { type: "since", value: val + ":00" };
        }
        var n = parseInt(timeValueInput.value, 10);
        if (!n || n < 1) return null;
        return { type: currentTimeType, value: n };
    }

    function doSearch() {
        var q = searchInput.value.trim();
        if (!q) return;

        clearResults();
        searchStatus.style.display = "flex";
        searchBtn.disabled = true;

        var payload = {
            query: q,
            search_type: currentSearchType,
            n_results: parseInt(nResultsInput.value, 10) || 10,
            time_filter: buildTimeFilter(),
            max_edits: currentMaxEdits,
        };

        fetch("/api/search", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(payload),
        })
        .then(function (r) { return r.json(); })
        .then(function (data) {
            searchStatus.style.display = "none";

            var hasFuzzy = data.fuzzy_results && data.fuzzy_results.length > 0;
            var hasSemantic = data.semantic_results && data.semantic_results.length > 0;

            if (hasFuzzy) {
                fuzzySection.style.display = "";
                fuzzyCount.textContent = data.fuzzy_count + " found";
                data.fuzzy_results.forEach(function (item) {
                    fuzzyList.appendChild(createFuzzyCard(item));
                });
            }

            if (hasSemantic) {
                semanticSection.style.display = "";
                semanticCount.textContent = data.semantic_count + " found";
                data.semantic_results.forEach(function (item) {
                    semanticList.appendChild(createSemanticCard(item));
                });
            }

            if (!hasFuzzy && !hasSemantic) {
                searchEmpty.style.display = "";
            }
        })
        .catch(function (err) {
            console.error("Search failed:", err);
            searchStatus.style.display = "none";
            searchEmpty.style.display = "";
        })
        .finally(function () {
            searchBtn.disabled = false;
        });
    }

    searchBtn.addEventListener("click", doSearch);
    searchInput.addEventListener("keydown", function (e) {
        if (e.key === "Enter") doSearch();
    });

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
})();
