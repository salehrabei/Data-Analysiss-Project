(function () {
    var presetGroup = document.getElementById("preset-group");
    var keywordInput = document.getElementById("keyword-input");
    var generateBtn = document.getElementById("generate-btn");
    var statusEl = document.getElementById("summary-status");
    var outputEl = document.getElementById("summary-output");
    var outputTitle = document.getElementById("output-title");
    var outputBody = document.getElementById("output-body");
    var errorEl = document.getElementById("summary-error");
    var errorText = document.getElementById("error-text");

    var selectedHours = 6;

    presetGroup.addEventListener("click", function (e) {
        var btn = e.target.closest(".preset-btn");
        if (!btn || btn.disabled) return;
        presetGroup.querySelectorAll(".preset-btn").forEach(function (b) {
            b.classList.remove("active");
        });
        btn.classList.add("active");
        selectedHours = parseInt(btn.dataset.hours, 10);
    });

    function setLoading(on) {
        statusEl.style.display = on ? "flex" : "none";
        generateBtn.disabled = on;
        presetGroup.querySelectorAll(".preset-btn").forEach(function (b) {
            b.disabled = on;
        });
        keywordInput.disabled = on;
    }

    function showError(msg) {
        errorText.textContent = msg;
        errorEl.style.display = "block";
    }

    function hideError() {
        errorEl.style.display = "none";
    }

    generateBtn.addEventListener("click", function () {
        var token = grecaptcha.getResponse();
        if (!token) {
            showError("Please complete the CAPTCHA verification.");
            return;
        }

        hideError();
        outputEl.style.display = "none";
        outputBody.textContent = "";
        setLoading(true);

        var label = selectedHours === 1
            ? "Last 1 hour"
            : "Last " + selectedHours + " hours";
        var keyword = keywordInput.value.trim();
        if (keyword) label += ' — "' + keyword + '"';
        outputTitle.textContent = label;

        var payload = {
            hours: selectedHours,
            captcha_token: token
        };
        if (keyword) payload.keyword = keyword;

        var receivedText = false;

        fetch("/api/summary", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(payload)
        })
            .then(function (resp) {
                if (!resp.ok) {
                    return resp.json().then(function (data) {
                        throw new Error(data.error || "Request failed");
                    });
                }

                var reader = resp.body.getReader();
                var decoder = new TextDecoder();
                var buffer = "";

                function read() {
                    reader.read().then(function (result) {
                        if (result.done) {
                            setLoading(false);
                            grecaptcha.reset();
                            return;
                        }

                        buffer += decoder.decode(result.value, { stream: true });
                        var lines = buffer.split("\n");
                        buffer = lines.pop();

                        for (var i = 0; i < lines.length; i++) {
                            var line = lines[i].trim();
                            if (!line.startsWith("data: ")) continue;
                            var data = line.slice(6);

                            if (data === "[DONE]") {
                                setLoading(false);
                                grecaptcha.reset();
                                return;
                            }

                            try {
                                var parsed = JSON.parse(data);
                                if (parsed.error) {
                                    setLoading(false);
                                    showError(parsed.error);
                                    grecaptcha.reset();
                                    return;
                                }
                                if (parsed.text) {
                                    if (!receivedText) {
                                        receivedText = true;
                                        setLoading(false);
                                        outputEl.style.display = "block";
                                    }
                                    outputBody.appendChild(
                                        document.createTextNode(parsed.text)
                                    );
                                }
                            } catch (e) {
                                // skip malformed or heartbeat lines
                            }
                        }

                        read();
                    });
                }

                read();
            })
            .catch(function (err) {
                setLoading(false);
                showError(err.message || "An unexpected error occurred.");
                grecaptcha.reset();
            });
    });
})();
