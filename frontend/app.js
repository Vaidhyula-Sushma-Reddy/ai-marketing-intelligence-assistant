document.addEventListener("DOMContentLoaded", () => {

    // Served by FastAPI at /ui/ -> call the API on the same origin.
    // Opened another way (e.g. VS Code Live Server) -> call the local API.
    const API_URL = window.location.pathname.startsWith("/ui")
        ? "/audit/crawl"
        : "http://127.0.0.1:8000/audit/crawl";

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

        results.classList.add("hidden");

        scoreContainer.innerHTML = "";
        pageContainer.innerHTML = "";
        brokenLinksContainer.innerHTML = "";
        recommendationsContainer.innerHTML = "";
        unverifiedContainer.innerHTML = "";

        statusMessage.textContent = "";
    }


    // Display SEO score
    function displayScore(score, pagesCount, duplicatesSkipped, stoppedEarly, timeBudget) {

        scoreContainer.innerHTML = `

            <h2>Overall SEO Score</h2>

            <h1>${escapeHtml(score.overall_score)}/100</h1>

            <p>Grade: ${escapeHtml(score.grade)}</p>

            <p>Pages crawled: ${escapeHtml(pagesCount)}</p>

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
                        <br><em>${escapeHtml(title.value || "(no title)")}</em>
                    </p>

                    <p>
                        <strong>Meta description:</strong>
                        ${escapeHtml(description.status || "N/A")}
                        ${description.reason && description.reason !== "OK" ? `(${escapeHtml(description.reason)})` : ""}
                        &middot; ${escapeHtml(description.length ?? 0)} characters
                        <br><em>${escapeHtml(description.value || "(no meta description)")}</em>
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

        // One line per URL: a footer link appears on every page, and
        // listing it 20 times hid the other links.
        const byUrl = new Map();

        links.forEach(link => {
            if (!byUrl.has(link.url)) {
                byUrl.set(link.url, { reason: link.reason, pages: [] });
            }
            byUrl.get(link.url).pages.push(link.source_page);
        });

        const groups = [...byUrl.entries()];

        unverifiedContainer.innerHTML = `
            <h3>Links that could not be checked (${groups.length})</h3>
            <p>Not counted as broken. Check these manually.</p>
            ${groups.slice(0, 20).map(([url, info]) => `
                <p>${escapeHtml(url)} &mdash; ${escapeHtml(info.reason)}
                (found on ${info.pages.length === 1
                    ? escapeHtml(info.pages[0])
                    : `${info.pages.length} pages, e.g. ${escapeHtml(info.pages[0])}`})</p>
            `).join("")}
            ${groups.length > 20 ? `<p>...and ${groups.length - 20} more (see the JSON response).</p>` : ""}
        `;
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
                        ${escapeHtml(item.action)}
                    </p>

                </div>

            `).join("")}

        `;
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
            data.time_budget_seconds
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
            "<p>Analyzing SEO performance...</p>";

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


            const data = await response.json();


            if (!response.ok) {

                // 422 validation errors return a list; others a string.
                const detail = Array.isArray(data.detail)
                    ? data.detail.map(error => error.msg).join("; ")
                    : data.detail;

                throw new Error(
                    detail || "Website analysis failed."
                );
            }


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