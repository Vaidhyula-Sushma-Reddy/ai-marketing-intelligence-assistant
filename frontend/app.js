document.addEventListener("DOMContentLoaded", () => {

    const API_URL = "http://127.0.0.1:8000/audit/crawl";

    const form = document.getElementById("audit-form");
    const urlInput = document.getElementById("website-url");
    const button = document.getElementById("audit-button");
    const statusMessage = document.getElementById("status-message");

    const results = document.getElementById("results");
    const scoreContainer = document.getElementById("score");
    const pageContainer = document.getElementById("page-results");
    const brokenLinksContainer = document.getElementById("broken-links");
    const recommendationsContainer = document.getElementById("recommendations");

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

        statusMessage.textContent = "";
    }


    // Display SEO score
    function displayScore(score, pagesCount) {

        scoreContainer.innerHTML = `

            <h2>Overall SEO Score</h2>

            <h1>${escapeHtml(score.overall_score)}/100</h1>

            <p>Grade: ${escapeHtml(score.grade)}</p>

            <p>Pages crawled: ${escapeHtml(pagesCount)}</p>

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

            return `

                <div class="page-result">

                    <h3>${escapeHtml(page.url)}</h3>

                    <p>
                        <strong>Title:</strong>
                        ${escapeHtml(title.status || "N/A")}
                        (${escapeHtml(title.length ?? 0)} characters)
                    </p>

                    <p>
                        <strong>Meta description:</strong>
                        ${escapeHtml(description.status || "N/A")}
                        (${escapeHtml(description.length ?? 0)} characters)
                    </p>

                    <p>
                        <strong>H1 headings:</strong>
                        ${escapeHtml(headings.h1_count ?? headings.count ?? 0)}
                    </p>

                    <p>
                        <strong>Image ALT coverage:</strong>
                        ${escapeHtml(images.alt_coverage_percentage ?? 0)}%
                    </p>

                    <p>
                        <strong>Canonical present:</strong>
                        ${indexability.canonical_present ? "Yes" : "No"}
                    </p>

                    <p>
                        <strong>Noindex:</strong>
                        ${indexability.noindex ? "Yes" : "No"}
                    </p>

                </div>

            `;

        }).join("");
    }


    // Display broken links
    function displayBrokenLinks(links) {

        if (!Array.isArray(links) || links.length === 0) {

            brokenLinksContainer.innerHTML =
                "<p>No broken links were reported.</p>";

            return;
        }

        brokenLinksContainer.innerHTML = links.map(link => `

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


    // Display AI recommendations
    function displayRecommendations(aiData) {

        const items = aiData?.recommendations || [];

        if (!Array.isArray(items) || items.length === 0) {

            recommendationsContainer.innerHTML =
                "<p>No recommendations available.</p>";

            return;
        }

        recommendationsContainer.innerHTML = `

            <p>
                <strong>Source:</strong>
                ${escapeHtml(aiData.source || "Unknown")}
            </p>

            ${items.map(item => `

                <div class="recommendation">

                    <h4>${escapeHtml(item.issue)}</h4>

                    <p>
                        <strong>Priority:</strong>
                        ${escapeHtml(item.priority)}
                    </p>

                    <p>
                        <strong>Page:</strong>
                        ${escapeHtml(item.page)}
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
            data.pages_crawled ?? data.pages.length
        );

        displayPages(data.pages);

        displayBrokenLinks(data.broken_links || []);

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

                throw new Error(
                    data.detail || "Website analysis failed."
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