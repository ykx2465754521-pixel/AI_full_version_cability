// ===== State =====
let movies = [];
let pollTimer = null;
let charts = {};

// ===== DOM refs =====
const $ = (sel) => document.querySelector(sel);
const $$ = (sel) => document.querySelectorAll(sel);

const emptyState = $("#empty-state");
const cardGrid = $("#card-grid");
const filterBar = $("#filter-bar");
const dashboard = $("#dashboard");
const progressContainer = $("#progress-container");
const progressFill = $("#progress-fill");
const progressText = $("#progress-text");
const statusText = $("#status-text");
const btnCrawl = $("#btn-crawl");
const btnDashboard = $("#btn-dashboard");
const btnCloseDashboard = $("#btn-close-dashboard");
const template = $("#card-template");

// ===== Init =====
document.addEventListener("DOMContentLoaded", async () => {
    await loadMovies();
    btnCrawl.addEventListener("click", startCrawl);
    btnDashboard.addEventListener("click", openDashboard);
    btnCloseDashboard.addEventListener("click", closeDashboard);

    $("#filter-rating").addEventListener("change", applyFilters);
    $("#filter-year").addEventListener("change", applyFilters);
    $("#filter-genre").addEventListener("change", applyFilters);
});

// ===== API calls =====
async function loadMovies() {
    try {
        const resp = await fetch("/api/movies");
        if (!resp.ok) throw new Error(`服务器错误 (${resp.status})`);
        const data = await resp.json();
        movies = data.movies;
        updateStatus(data.total, data.analyzed);
        if (data.total === 0) {
            showEmpty();
        } else {
            showCards();
            populateFilters();
        }
    } catch (e) {
        statusText.textContent = "加载失败: " + e.message;
    }
}

async function startCrawl() {
    btnCrawl.disabled = true;
    btnCrawl.classList.add("loading");
    statusText.textContent = "正在启动爬虫...";

    try {
        const resp = await fetch("/api/crawl", { method: "POST" });
        const data = await resp.json();
        if (data.status === "already_running") {
            statusText.textContent = "爬虫已在运行中";
            btnCrawl.disabled = false;
            btnCrawl.classList.remove("loading");
        } else {
            progressContainer.classList.remove("hidden");
            pollProgress();
        }
    } catch (e) {
        statusText.textContent = "启动失败: " + e.message;
        btnCrawl.disabled = false;
        btnCrawl.classList.remove("loading");
    }
}

async function pollProgress() {
    try {
        const resp = await fetch("/api/crawl/status");
        const p = await resp.json();

        if (p.phase === "list") {
            const pct = (p.page / 10) * 100;
            progressFill.style.width = pct + "%";
            progressText.textContent = `正在爬取列表 ${p.page}/10 页`;
        } else if (p.phase === "done") {
            progressFill.style.width = "100%";
            progressText.textContent = "爬取完成！";
            btnCrawl.disabled = false;
            btnCrawl.classList.remove("loading");
            setTimeout(() => progressContainer.classList.add("hidden"), 2000);
            await loadMovies();
            return;
        }

        if (p.running) {
            pollTimer = setTimeout(pollProgress, 1000);
        }
    } catch (e) {
        statusText.textContent = "获取进度失败";
        btnCrawl.disabled = false;
        btnCrawl.classList.remove("loading");
    }
}

async function analyzeMovie(movieId, btn) {
    btn.disabled = true;
    btn.classList.add("loading");
    try {
        const resp = await fetch(`/api/analyze/${movieId}`, { method: "POST" });
        if (!resp.ok) {
            const err = await resp.json();
            alert("分析失败: " + (err.detail || "未知错误"));
            btn.disabled = false;
            btn.classList.remove("loading");
            return;
        }
        const data = await resp.json();
        // Mark card as analyzed
        const card = btn.closest(".movie-card");
        card.classList.add("analyzed");
        card.querySelector(".analysis-badge").classList.remove("hidden");
        btn.textContent = "✅ 已分析";
        btn.disabled = true;
        btn.classList.remove("loading");

        // Update dashboard if open
        if (!dashboard.classList.contains("hidden")) {
            await loadDashboardCharts();
        }
        await loadMovies(); // refresh counts
        applyFilters();
    } catch (e) {
        alert("分析请求失败: " + e.message);
        btn.disabled = false;
        btn.classList.remove("loading");
    }
}

// ===== Render =====
function showEmpty() {
    emptyState.classList.remove("hidden");
    cardGrid.classList.add("hidden");
    filterBar.classList.add("hidden");
}

function showCards() {
    emptyState.classList.add("hidden");
    cardGrid.classList.remove("hidden");
    filterBar.classList.remove("hidden");
    cardGrid.innerHTML = "";
    movies.forEach((m) => {
        const clone = template.content.cloneNode(true);
        const card = clone.querySelector(".movie-card");
        if (m.has_analysis) card.classList.add("analyzed");

        // Poster
        const img = clone.querySelector(".card-poster img");
        if (m.poster_url) {
            img.src = m.poster_url;
            img.alt = m.title;
        } else {
            img.style.display = "none";
            img.nextElementSibling.style.display = "flex";
        }

        clone.querySelector(".card-rank").textContent = `#${m.rank}`;
        clone.querySelector(".card-title").textContent = m.title;
        clone.querySelector(".card-year").textContent = m.release_date || "";
        clone.querySelector(".card-genres").textContent = (m.genres || []).map(g => `#${g}`).join(" ");
        clone.querySelector(".rating-num").textContent = m.rating;
        clone.querySelector(".rating-count").textContent = m.rating_count ? `${(m.rating_count/10000).toFixed(1)}万人评价` : "";
        clone.querySelector(".card-cast").textContent = "主演: " + (m.cast || []).slice(0, 3).join(" / ");

        if (m.has_analysis) {
            clone.querySelector(".analysis-badge").classList.remove("hidden");
        }

        // Reviews
        if (m.short_reviews && m.short_reviews.length > 0) {
            const reviewsDiv = clone.querySelector(".card-reviews");
            reviewsDiv.classList.remove("hidden");
            const list = reviewsDiv.querySelector(".review-list");
            m.short_reviews.forEach((r) => {
                const li = document.createElement("li");
                li.innerHTML = `<span class="review-author">${escapeHtml(r.author)}</span>: ${escapeHtml(r.content).substring(0, 60)}...`;
                list.appendChild(li);
            });
        }

        // Analyze button
        const btn = clone.querySelector(".btn-analyze");
        if (m.has_analysis) {
            btn.textContent = "✅ 已分析";
            btn.disabled = true;
        } else {
            btn.addEventListener("click", () => analyzeMovie(m.id, btn));
        }

        cardGrid.appendChild(clone);
    });
    updateStatus(movies.length, movies.filter(m => m.has_analysis).length);
}

function populateFilters() {
    const years = new Set();
    const genres = new Set();
    movies.forEach(m => {
        if (m.release_date) years.add(m.release_date);
        (m.genres || []).forEach(g => genres.add(g));
    });
    const yearSelect = $("#filter-year");
    yearSelect.innerHTML = '<option value="">全部年份</option>';
    [...years].sort().forEach(y => {
        yearSelect.innerHTML += `<option value="${y}">${y}</option>`;
    });
    const genreSelect = $("#filter-genre");
    genreSelect.innerHTML = '<option value="">全部类型</option>';
    [...genres].sort().forEach(g => {
        genreSelect.innerHTML += `<option value="${g}">${g}</option>`;
    });
}

function applyFilters() {
    const ratingFilter = $("#filter-rating").value;
    const yearFilter = $("#filter-year").value;
    const genreFilter = $("#filter-genre").value;
    const cards = $$(".movie-card");
    const allMovies = movies;

    cards.forEach((card, i) => {
        const m = allMovies[i];
        if (!m) return;
        let show = true;
        if (ratingFilter === "9" && m.rating < 9) show = false;
        if (ratingFilter === "8" && (m.rating < 8 || m.rating >= 9)) show = false;
        if (ratingFilter === "0" && m.rating >= 8) show = false;
        if (yearFilter && m.release_date !== yearFilter) show = false;
        if (genreFilter && !(m.genres || []).includes(genreFilter)) show = false;
        card.style.display = show ? "" : "none";
    });
}

// ===== Dashboard =====
async function openDashboard() {
    dashboard.classList.remove("hidden");
    document.body.style.overflow = "hidden";
    await loadDashboardCharts();
}

function closeDashboard() {
    dashboard.classList.add("hidden");
    document.body.style.overflow = "";
}

async function loadDashboardCharts() {
    try {
        const resp = await fetch("/api/analysis/summary");
        const data = await resp.json();
        if (data.analyzed === 0) {
            alert("还没有电影被分析，请先点击卡片上的 AI 分析按钮");
            return;
        }
        renderCharts(data.charts);
    } catch (e) {
        console.error("Failed to load dashboard:", e);
    }
}

function renderCharts(chartData) {
    if (typeof echarts === 'undefined') {
        console.error('ECharts 未加载，请检查网络连接');
        return;
    }
    const warmTheme = {
        color: ["#ff7b54", "#f5c542", "#ffbb5e", "#ff9a76", "#ffd56b",
                "#ff6b6b", "#feca57", "#ff9ff3", "#54a0ff", "#5f27cd"]
    };

    // 1. Rating distribution (bar)
    if (!charts.rating) charts.rating = echarts.init($("#chart-rating"));
    charts.rating.setOption({
        ...warmTheme,
        tooltip: { trigger: "axis" },
        xAxis: { type: "category", data: chartData.rating_distribution?.categories || [],
                 axisLabel: { color: "#9a8aaa" } },
        yAxis: { type: "value", axisLabel: { color: "#9a8aaa" } },
        series: [{ type: "bar", data: chartData.rating_distribution?.values || [],
                   itemStyle: { borderRadius: [6, 6, 0, 0] } }],
        grid: { top: 10, right: 20, bottom: 30, left: 40 },
    });

    // 2. Genre breakdown (pie)
    if (!charts.genre) charts.genre = echarts.init($("#chart-genre"));
    const genreData = (chartData.genre_breakdown?.names || []).map((n, i) => ({
        name: n, value: chartData.genre_breakdown?.values?.[i] || 0
    }));
    charts.genre.setOption({
        ...warmTheme,
        tooltip: { trigger: "item", formatter: "{b}: {c} ({d}%)" },
        series: [{
            type: "pie", radius: ["45%", "75%"], center: ["50%", "55%"],
            data: genreData, emphasis: { itemStyle: { shadowBlur: 10, shadowColor: "rgba(0,0,0,0.5)" } },
            label: { color: "#9a8aaa", fontSize: 11 },
        }],
    });

    // 3. Year trend (line)
    if (!charts.year) charts.year = echarts.init($("#chart-year"));
    charts.year.setOption({
        ...warmTheme,
        tooltip: { trigger: "axis" },
        xAxis: { type: "category", data: chartData.year_trend?.categories || [],
                 axisLabel: { color: "#9a8aaa", rotate: 45 } },
        yAxis: { type: "value", axisLabel: { color: "#9a8aaa" } },
        series: [{
            type: "line", data: chartData.year_trend?.values || [],
            smooth: true, areaStyle: { opacity: 0.15 },
            lineStyle: { width: 2 },
        }],
        grid: { top: 10, right: 20, bottom: 40, left: 40 },
    });

    // 4. Top actors (horizontal bar)
    if (!charts.actor) charts.actor = echarts.init($("#chart-actor"));
    const actorNames = chartData.top_actors?.names || [];
    const actorValues = chartData.top_actors?.values || [];
    charts.actor.setOption({
        ...warmTheme,
        tooltip: { trigger: "axis" },
        xAxis: { type: "value", axisLabel: { color: "#9a8aaa" } },
        yAxis: { type: "category", data: actorNames.reverse(),
                 axisLabel: { color: "#9a8aaa", fontSize: 10 },
                 inverse: true },
        series: [{
            type: "bar", data: actorValues.reverse(),
            itemStyle: { borderRadius: [0, 6, 6, 0] },
        }],
        grid: { top: 10, right: 20, bottom: 20, left: 80 },
    });

    // 5. Rating vs reviews (scatter)
    if (!charts.scatter) charts.scatter = echarts.init($("#chart-scatter"));
    const scatterPoints = (chartData.rating_vs_reviews || []).map(p => [p.rating, p.count, p.title]);
    charts.scatter.setOption({
        ...warmTheme,
        tooltip: {
            trigger: "item",
            formatter: (params) => `${params.value[2]}<br/>评分: ${params.value[0]}<br/>评论: ${params.value[1]}`,
        },
        xAxis: { type: "value", name: "评分", axisLabel: { color: "#9a8aaa" } },
        yAxis: { type: "value", name: "评论数", axisLabel: { color: "#9a8aaa" } },
        series: [{
            type: "scatter", data: scatterPoints,
            symbolSize: (val) => Math.sqrt(val[1] / 50000) + 8,
        }],
        grid: { top: 10, right: 20, bottom: 40, left: 60 },
    });
}

// ===== Helpers =====
function updateStatus(total, analyzed) {
    if (total === 0) {
        statusText.textContent = "就绪 — 点击「爬取数据」开始";
    } else {
        statusText.textContent = `已爬取 ${total} 部 | 已分析 ${analyzed} 部`;
    }
}

function escapeHtml(str) {
    const div = document.createElement("div");
    div.textContent = str;
    return div.innerHTML;
}

// Resize charts on window resize
window.addEventListener("resize", () => {
    Object.values(charts).forEach(c => c?.resize?.());
});
