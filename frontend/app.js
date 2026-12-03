document.addEventListener("DOMContentLoaded", () => {

    // Served by FastAPI at /ui/ -> call the API on the same origin.
    // Opened another way (e.g. VS Code Live Server) -> call the local API.
    // Streaming version of /audit/crawl: live progress, then the same JSON.
    const API_URL = window.location.pathname.startsWith("/ui")
        ? "/audit/stream"
        : "http://127.0.0.1:8000/audit/stream";

    // Increased to cancel a typing animation that is still running.
    let typingRun = 0;

    // Shown above the progress line once the pages are on screen.
    let pagesReadyNote = "";

    // Pages received while the audit is still running.
    let livePages = [];

    // The last progress line, redrawn when the page count changes.
    let lastProgressEvent = null;

    function pagesText(count) {
        const n = Number(count) || 0;
        return n === 1 ? "1 page" : `${n} pages`;
    }

    // Very long titles or descriptions (some pages put a whole article in
    // the meta description) are shortened on screen. The character count
    // shown next to them is always the full length.
    const MAX_SHOWN_CHARS = 300;

    function shortText(value) {
        const text = String(value);
        return text.length > MAX_SHOWN_CHARS
            ? `${text.slice(0, MAX_SHOWN_CHARS)}… (shortened here)`
            : text;
    }

    const form = document.getElementById("audit-form");
    const urlInput = document.getElementById("website-url");
    const button = document.getElementById("audit-button");
    const statusMessage = document.getElementById("status-message");

    const results = document.getElementById("results");
    const scoreContainer = document.getElementById("score");
    const pageContainer = document.getElementById("page-results");
    const brokenLinksContainer = document.getElementById("broken-links");
    const recommendationsContainer = document.getElementById("recommendations");
    const unverifiedContainer = document.getElementById("unverified-links");

    let controller = null;


    // Prevent HTML injection
    function escapeHtml(value) {

        return String(value ?? "").replace(/[&<>"']/g, char => {

            const entities = {
                "&": "&amp;",
                "<": "&lt;",
                ">": "&gt;",
                '"': "&quot;",
                "'": "&#039;"
            };

            return entities[char];

        });
    }


    // Clear previous results
    function clearResults() {

        typingRun += 1;
        pagesReadyNote = "";
        livePages = [];
        lastProgressEvent = null;

        results.classList.add("hidden");

        scoreContainer.innerHTML = "";
        pageContainer.innerHTML = "";
        brokenLinksContainer.innerHTML = "";
        recommendationsContainer.innerHTML = "";
        unverifiedContainer.innerHTML = "";

        statusMessage.textContent = "";
    }


    // Display SEO score
    function displayScore(score, pagesCount, duplicatesSkipped, stoppedEarly, timeBudget,
                          pageLimitReached, maxPages) {

        scoreContainer.innerHTML = `

            <h2>Overall SEO Score</h2>

            <h1>${escapeHtml(score.overall_score)}/100</h1>

            <p>Grade: ${escapeHtml(score.grade)}</p>

            <p>Pages crawled: ${escapeHtml(pagesCount)}</p>

            ${pageLimitReached
                ? `<p class="warning">This website has more pages than the ${escapeHtml(maxPages)}-page
                   limit. The audit covers the first ${escapeHtml(pagesCount)} pages it found by
                   following links from the start page, so the score describes those pages,
                   not the whole site.</p>`
                : ""}

            ${stoppedEarly
                ? `<p class="warning">The audit reached its ${escapeHtml(timeBudget)}-second time limit
                   before finishing. It covers only the pages below, and links it had no time to
                   check are listed under "Links that could not be checked".</p>`
                : ""}

            ${duplicatesSkipped > 0
                ? `<p>Duplicate URLs skipped (same canonical page): ${escapeHtml(duplicatesSkipped)}</p>`
                : ""}

            ${score.metric_scores ? `
                <table class="breakdown">
                    ${Object.entries(score.metric_scores).map(([name, points]) => `
                        <tr>
                            <td>${escapeHtml(name.replace("_", " "))}</td>
                            <td>${escapeHtml(points)} / 20</td>
                        </tr>
                    `).join("")}
                </table>
            ` : ""}

        `;
    }


    // Display page analysis
    function displayPages(pages) {

        if (!Array.isArray(pages) || pages.length === 0) {

            pageContainer.innerHTML = "<p>No pages analyzed.</p>";

            return;
        }

        pageContainer.innerHTML = pages.map(page => {

            const metadata = page.metadata || {};
            const title = metadata.title || {};
            const description = metadata.meta_description || {};
            const headings = page.headings || {};
            const images = page.images || {};
            const indexability = page.indexability || {};
            const content = page.content || {};

            return `

                <div class="page-result">

                    <h3>${escapeHtml(page.url)}</h3>

                    ${content.likely_needs_javascript ? `
                        <p class="warning">
                            &#9888; This page's content seems to be added by JavaScript
                            (only ${escapeHtml(content.visible_text_length)} characters of text in the HTML).
                            The crawler does not run JavaScript, so the results below may describe
                            an empty page rather than what visitors see.
                        </p>
                    ` : ""}

                    <p>
                        <strong>Title:</strong>
                        ${escapeHtml(title.status || "N/A")}
                        ${title.reason && title.reason !== "OK" ? `(${escapeHtml(title.reason)})` : ""}
                        &middot; ${escapeHtml(title.length ?? 0)} characters
                        <br><em>${escapeHtml(title.value ? shortText(title.value) : "(no title)")}</em>
                    </p>

                    <p>
                        <strong>Meta description:</strong>
                        ${escapeHtml(description.status || "N/A")}
                        ${description.reason && description.reason !== "OK" ? `(${escapeHtml(description.reason)})` : ""}
                        &middot; ${escapeHtml(description.length ?? 0)} characters
                        <br><em>${escapeHtml(description.value ? shortText(description.value) : "(no meta description)")}</em>
                    </p>

                    <p>
                        <strong>H1 heading:</strong>
                        ${escapeHtml(headings.status || "N/A")}
                        &middot; ${escapeHtml(headings.message || "")}
                    </p>

                    <p>
                        <strong>Image ALT text:</strong>
                        ${images.total_images
                            ? `${escapeHtml(images.alt_coverage_percentage)}% coverage, ${escapeHtml(images.missing_alt)} missing`
                            : "No images"}
                    </p>

                    <p>
                        <strong>Canonical present:</strong>
                        ${indexability.canonical_present ? "Yes" : "No"}
                    </p>

                    <p>
                        <strong>Noindex:</strong>
                        ${indexability.noindex
                            ? `Yes (${escapeHtml(indexability.noindex_source)})`
                            : "No"}
                    </p>

                </div>

            `;

        }).join("");
    }


    // Display broken links
    function displayBrokenLinks(links) {

        if (!Array.isArray(links) || links.length === 0) {

            brokenLinksContainer.innerHTML =
                "<h3>Broken internal links</h3><p>No broken links found.</p>";

            return;
        }

        brokenLinksContainer.innerHTML = `<h3>Broken internal links (${links.length})</h3>` + links.map(link => `

            <div class="broken-link">

                <p>
                    <strong>URL:</strong>
                    ${escapeHtml(link.url)}
                </p>

                <p>
                    <strong>Source page:</strong>
                    ${escapeHtml(link.source_page)}
                </p>

                <p>
                    <strong>Status:</strong>
                    ${escapeHtml(link.status_code ?? link.error ?? "Unknown")}
                </p>

            </div>

        `).join("");
    }


    // Display links that could not be checked (timeouts, rate limits)
    function displayUnverifiedLinks(links) {

        if (!Array.isArray(links) || links.length === 0) {
            unverifiedContainer.innerHTML = "";
            return;
        }

        // File downloads (.tgz, .zip, .pdf ...) are summed up in one line:
        // python.org left 3,500 unchecked tarballs, which hid the page links.
        const files = new Set(links.filter(link => link.file_download).map(link => link.url));
        const pageLinks = links.filter(link => !link.file_download);

        // One line per URL: a footer link appears on every page, and
        // listing it 20 times hid the other links.
        const byUrl = new Map();

        pageLinks.forEach(link => {
            if (!byUrl.has(link.url)) {
                byUrl.set(link.url, { reason: link.reason, pages: [] });
            }
            byUrl.get(link.url).pages.push(link.source_page);
        });

        const groups = [...byUrl.entries()];

        unverifiedContainer.innerHTML = `
            <h3>Links that could not be checked (${groups.length + files.size})</h3>
            <p>Not counted as broken. Check these manually.</p>
            ${files.size > 0
                ? `<p><strong>${files.size} file downloads</strong> (for example ${escapeHtml([...files][0])})
                   were not checked; they are listed in the JSON response.</p>`
                : ""}
            ${groups.slice(0, 20).map(([url, info]) => `
                <p>${escapeHtml(url)} &mdash; ${escapeHtml(info.reason)}
                (found on ${info.pages.length === 1
                    ? escapeHtml(info.pages[0])
                    : `${info.pages.length} pages, e.g. ${escapeHtml(info.pages[0])}`})</p>
            `).join("")}
            ${groups.length > 20 ? `<p>...and ${groups.length - 20} more (see the JSON response).</p>` : ""}
        `;
    }


    function sleep(ms) {
        return new Promise(resolve => setTimeout(resolve, ms));
    }


    // Type the (already validated) action texts one after another, like a
    // chat answer being written. textContent is used, so no HTML escaping
    // is needed. Skipped for users who prefer reduced motion.
    async function typeActions(texts) {

        const run = ++typingRun;
        const spans = recommendationsContainer.querySelectorAll(".action-text");
        const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

        for (let i = 0; i < spans.length; i++) {

            const text = texts[i] || "";

            if (reduceMotion) {
                spans[i].textContent = text;
                continue;
            }

            spans[i].classList.add("typing");

            for (let shown = 2; shown < text.length; shown += 2) {
                if (run !== typingRun) return;   // a new audit started
                spans[i].textContent = text.slice(0, shown);
                await sleep(15);
            }

            spans[i].textContent = text;
            spans[i].classList.remove("typing");
        }
    }


    // Live progress while the audit runs (events from /audit/stream).
    function displayProgress(event) {

        // Show each page as soon as it is audited.
        if (event.stage === "page_done") {
            livePages.push(event.page);
            displayPages(livePages);
            pagesReadyNote = `${pagesText(event.pages_crawled)} audited so far (results below).`;
            if (lastProgressEvent) displayProgress(lastProgressEvent);   // refresh the note
            return;
        }

        // All pages are final (in their found order) before the link checks
        // end: show them now.
        if (event.stage === "pages_done") {
            displayPages(event.pages || []);
            pagesReadyNote = `${pagesText(event.pages_crawled)} audited (results below).
                Broken links, the score and the action list will appear when the link checks finish.`;
            if (lastProgressEvent) displayProgress(lastProgressEvent);
            return;
        }

        lastProgressEvent = event;

        let text;
        let done = null;
        let total = null;

        if (event.stage === "crawling") {
            // Pages load several at a time and finish in any order, so the
            // count comes from the pages actually received.
            done = livePages.length;
            total = event.max_pages;
            text = `Loading ${escapeHtml(event.url)} (${done} of up to ${total} pages done)`;
        } else if (event.stage === "checking_links") {
            // Pages may still be crawled while links are checked.
            done = event.checked;
            total = event.total;
            text = `Checked ${escapeHtml(event.checked)} of ${escapeHtml(event.total)} links found so far`
                + (livePages.length ? ` (${pagesText(livePages.length)} audited)` : "");
        } else if (event.stage === "rechecking_links") {
            text = `Re-checking ${escapeHtml(event.links)} links that did not answer in time...`;
        } else if (event.stage === "scoring") {
            text = "Calculating the SEO score...";
        } else if (event.stage === "writing_actions") {
            text = "Writing this week's action list...";
        } else {
            return;
        }

        scoreContainer.innerHTML = `
            <div class="progress-box">
                ${pagesReadyNote ? `<p>${pagesReadyNote}</p>` : ""}
                <p><span class="spinner"></span> ${text}</p>
                ${total
                    ? `<progress max="${escapeHtml(total)}" value="${escapeHtml(done)}"></progress>`
                    : `<progress></progress>`}
            </div>
        `;
    }


    // Read the Server-Sent Events stream; returns the final audit JSON.
    async function readAuditStream(response) {

        const reader = response.body.getReader();
        const decoder = new TextDecoder();
        let buffer = "";

        while (true) {

            const { value, done } = await reader.read();

            if (done) {
                throw new Error("The connection closed before the audit finished.");
            }

            buffer += decoder.decode(value, { stream: true });

            // Events are separated by a blank line.
            let end;
            while ((end = buffer.indexOf("\n\n")) !== -1) {

                const block = buffer.slice(0, end);
                buffer = buffer.slice(end + 2);

                let kind = "message";
                let data = "";

                block.split("\n").forEach(line => {
                    if (line.startsWith("event: ")) kind = line.slice(7);
                    if (line.startsWith("data: ")) data += line.slice(6);
                });

                const payload = JSON.parse(data);

                if (kind === "progress") displayProgress(payload);
                if (kind === "error") throw new Error(payload.detail || "Website analysis failed.");
                if (kind === "result") return payload;
            }
        }
    }


    // Display AI recommendations
    function displayRecommendations(aiData) {

        const items = aiData?.recommendations || [];

        if (!Array.isArray(items) || items.length === 0) {

            recommendationsContainer.innerHTML =
                "<p>No recommendations available.</p>";

            return;
        }

        recommendationsContainer.innerHTML = `

            <h3>Action list for this week</h3>

            <p>
                <strong>Source:</strong>
                ${aiData.source === "gemini"
                    ? "Gemini (LLM)"
                    : `Rule-based fallback &mdash; ${escapeHtml(aiData.fallback_reason || "")}`}
            </p>

            ${items.map(item => `

                <div class="recommendation">

                    <h4>${escapeHtml(item.issue)}</h4>

                    <p>
                        <strong>Priority:</strong>
                        ${escapeHtml(item.priority)}
                    </p>

                    <p>
                        <strong>Pages affected (${escapeHtml(item.page_count)}):</strong>
                        ${escapeHtml((item.pages || []).slice(0, 3).join(", "))}
                        ${(item.pages || []).length > 3 ? "and more" : ""}
                    </p>

                    <p>
                        <strong>Action:</strong>
                        <span class="action-text"></span>
                    </p>

                </div>

            `).join("")}

        `;

        typeActions(items.map(item => item.action || ""));
    }


    // Display complete results
    function displayResults(data) {

        // Handle unsuccessful crawling
        if (
            !Array.isArray(data.pages) ||
            data.pages.length === 0
        ) {

            clearResults();

            statusMessage.textContent =
                "Website could not be crawled. Please check the URL or try again.";

            return false;
        }


        const score = data.seo_score || {
            overall_score: 0,
            grade: "N/A"
        };


        displayScore(
            score,
            data.pages_crawled ?? data.pages.length,
            (data.duplicates_skipped || []).length,
            data.stopped_early,
            data.time_budget_seconds,
            data.page_limit_reached,
            data.max_pages
        );

        displayPages(data.pages);

        displayBrokenLinks(data.broken_links || []);

        displayUnverifiedLinks(data.unverified_links || []);

        displayRecommendations(data.ai_recommendations || {});


        results.classList.remove("hidden");

        return true;
    }


    // Clear results when URL is removed
    urlInput.addEventListener("input", () => {

        if (urlInput.value.trim() === "") {

            if (controller) {

                controller.abort();

                controller = null;
            }

            clearResults();

            button.disabled = false;
            button.textContent = "Analyze Website";
        }

    });


    // Handle form submission
    form.addEventListener("submit", async (event) => {

        event.preventDefault();

        const url = urlInput.value.trim();


        if (!url) {

            clearResults();

            statusMessage.textContent =
                "Please enter a website URL.";

            return;
        }


        // Validate URL
        let parsedUrl;

        try {

            parsedUrl = new URL(url);

            if (
                !["http:", "https:"].includes(parsedUrl.protocol) ||
                !parsedUrl.hostname
            ) {
                throw new Error("Invalid URL");
            }

        } catch {

            clearResults();

            statusMessage.textContent =
                "Please enter a valid HTTP or HTTPS website URL.";

            return;
        }


        // Cancel previous request
        if (controller) {

            controller.abort();
        }


        controller = new AbortController();

        const currentController = controller;


        button.disabled = true;
        button.textContent = "Analyzing...";

        statusMessage.textContent =
            "Analyzing website. Please wait...";


        results.classList.remove("hidden");

        scoreContainer.innerHTML =
            '<div class="progress-box"><p><span class="spinner"></span> Starting the audit...</p></div>';

        pageContainer.innerHTML = "";
        brokenLinksContainer.innerHTML = "";
        recommendationsContainer.innerHTML = "";


        try {

            const response = await fetch(API_URL, {

                method: "POST",

                headers: {
                    "Content-Type": "application/json"
                },

                body: JSON.stringify({
                    url: url
                }),

                signal: currentController.signal

            });


            if (!response.ok) {

                const errorData = await response.json();

                // 422 validation errors return a list; others a string.
                const detail = Array.isArray(errorData.detail)
                    ? errorData.detail.map(error => error.msg).join("; ")
                    : errorData.detail;

                throw new Error(
                    detail || "Website analysis failed."
                );
            }


            const data = await readAuditStream(response);


            // Ignore results if the user has cleared the input
            if (
                currentController !== controller ||
                urlInput.value.trim() === ""
            ) {
                return;
            }


            const success = displayResults(data);


            if (success) {

                statusMessage.textContent =
                    "Website analysis completed successfully!";

            }

        } catch (error) {

            if (error.name === "AbortError") {
                return;
            }


            if (currentController !== controller) {
                return;
            }


            clearResults();

            statusMessage.textContent =
                "Analysis failed: " + error.message;

            console.error("SEO Audit Error:", error);


        } finally {

            if (currentController === controller) {

                controller = null;

                button.disabled = false;
                button.textContent = "Analyze Website";
            }

        }

    });

});