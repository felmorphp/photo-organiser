/* ==========================================================================
   Photo Organizer — Visual Carousel Gallery Client
   Hierarchy: Años -> Meses (random covers) -> Semanas -> Fotos (max 15/carousel)
   ========================================================================== */

(() => {
  "use strict";

  const SPANISH_MONTHS_SHORT = [
    "", "ene", "feb", "mar", "abr", "may", "jun",
    "jul", "ago", "sep", "oct", "nov", "dic"
  ];
  const SPANISH_DAYS = ["Dom", "Lun", "Mar", "Mié", "Jue", "Vie", "Sáb"];

  // -- State ----------------------------------------------------------------

  const state = {
    level: "years",           // "years" | "months" | "weeks" | "photos"
    year: null,
    month: null,
    week: null,
    layout: localStorage.getItem("gallery_layout") || "carousel",
    chunkSize: Math.min(15, Math.max(1, Number(localStorage.getItem("gallery_chunk") || 15))),
    yearsCache: null,
    monthsCache: new Map(),   // year -> payload
    weeksCache: new Map(),    // "YYYY-MM" -> payload
    photosCache: new Map(),   // "YYYY-MM-W" -> payload
    currentPhotos: [],
    currentWeekTitle: "",
    lbIndex: 0,
    lbZoomed: false,
    slideshowTimer: null,
    activeObserver: null,
  };

  // -- DOM references -------------------------------------------------------

  const stage = document.getElementById("stage");
  const breadcrumbsEl = document.getElementById("breadcrumbs");
  const btnShuffle = document.getElementById("btn-shuffle");
  const layoutToggle = document.getElementById("layout-toggle");
  const chunkPicker = document.getElementById("chunk-picker");
  const chunkSelect = document.getElementById("chunk-size");
  const btnSlideshow = document.getElementById("btn-slideshow");
  const btnTheme = document.getElementById("btn-theme");
  const themeIcon = document.getElementById("theme-icon");

  // Lightbox elements
  const lightbox = document.getElementById("lightbox");
  const lbImg = document.getElementById("lb-img");
  const lbSpinner = document.getElementById("lb-spinner");
  const lbCounter = document.getElementById("lb-counter");
  const lbDate = document.getElementById("lb-date");
  const lbDims = document.getElementById("lb-dims");
  const lbDownload = document.getElementById("lb-download");
  const lbPlay = document.getElementById("lb-play");
  const lbZoom = document.getElementById("lb-zoom");
  const lbClose = document.getElementById("lb-close");
  const lbPrev = document.getElementById("lb-prev");
  const lbNext = document.getElementById("lb-next");
  const lbFilmstrip = document.getElementById("lb-filmstrip");
  const lbProgress = document.getElementById("lb-progress");
  const lbCanvas = document.getElementById("lb-canvas");

  // Video modal elements
  const videoModal = document.getElementById("video-modal");
  const vmTitle = document.getElementById("vm-title");
  const vmPlayer = document.getElementById("vm-player");
  const vmClose = document.getElementById("vm-close");

  // -- Utilities ------------------------------------------------------------

  const fmtNum = (n) => new Intl.NumberFormat("es-ES").format(n || 0);

  function formatTitleWithCitiesHtml(baseTitle, cities) {
    if (!cities || !cities.length) return baseTitle;
    return `${baseTitle} <span class="city-suffix">(${cities.join(" - ")})</span>`;
  }

  function formatWeekTitleHtml(baseTitle, cities) {
    if (!cities || !cities.length) return baseTitle;
    return `${baseTitle} <span class="week-city-inline">· ${cities.join(" - ")}</span>`;
  }

  async function promptEditLocation({ year, month, week = 0, currentLabel = "", titleHint = "" }) {
    const promptMsg = week
      ? `Ubicación para ${titleHint}\n(Ejemplo: Madrid - Barcelona · Deja vacío para usar el GPS automático)`
      : `Ubicación para ${titleHint}\n(Ejemplo: Rumanía · o Bucarest - Brașov · Deja vacío para usar el GPS automático)`;
    const input = window.prompt(promptMsg, currentLabel || "");
    if (input === null) return;
    await fetch("/api/gallery/location", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ year, month, week, label: input.trim() }),
    });
    // Clear caches so updated location rolls up across week -> month -> year
    state.yearsCache = null;
    state.monthsCache.delete(year);
    state.weeksCache.delete(`${year}-${month}`);
    if (week) state.photosCache.delete(`${year}-${month}-${week}`);
    if (state.level === "weeks") {
      openWeeks(year, month, { direction: "in", push: false });
    } else if (state.level === "photos") {
      openWeekPhotos(year, month, state.week, { direction: "in", push: false });
    } else if (state.level === "months") {
      openMonths(year, { direction: "in", push: false });
    }
  }

  function thumbUrl(id, size = 400) {
    return `/api/thumb/${id}?size=${size}`;
  }

  function formatDateEs(iso) {
    if (!iso) return "";
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) return iso.slice(0, 10);
    const dayName = SPANISH_DAYS[d.getDay()];
    const day = d.getDate();
    const mon = SPANISH_MONTHS_SHORT[d.getMonth() + 1];
    const yr = d.getFullYear();
    const hh = String(d.getHours()).padStart(2, "0");
    const mm = String(d.getMinutes()).padStart(2, "0");
    return `${dayName} ${day} ${mon} ${yr} · ${hh}:${mm}`;
  }

  function shortDayEs(iso) {
    if (!iso) return "";
    const m = iso.match(/^(\d{4})-(\d{2})-(\d{2})/);
    if (!m) return "";
    return `${Number(m[3])} ${SPANISH_MONTHS_SHORT[Number(m[2])]}`;
  }

  function formatDuration(sec) {
    const s = Math.max(0, Math.round(sec || 0));
    const m = Math.floor(s / 60);
    const r = s % 60;
    return `${m}:${String(r).padStart(2, "0")}`;
  }

  function cleanupObserver() {
    if (state.activeObserver) {
      state.activeObserver.disconnect();
      state.activeObserver = null;
    }
  }

  function makeCarouselWrapper(trackEl) {
    const wrapper = document.createElement("div");
    wrapper.className = "carousel-wrapper";

    const prev = document.createElement("button");
    prev.className = "carousel-arrow prev";
    prev.type = "button";
    prev.setAttribute("aria-label", "Desplazar a la izquierda");
    prev.textContent = "‹";

    const next = document.createElement("button");
    next.className = "carousel-arrow next";
    next.type = "button";
    next.setAttribute("aria-label", "Desplazar a la derecha");
    next.textContent = "›";

    const scrollStep = () => Math.max(320, Math.round(trackEl.clientWidth * 0.78));
    prev.addEventListener("click", () => trackEl.scrollBy({ left: -scrollStep(), behavior: "smooth" }));
    next.addEventListener("click", () => trackEl.scrollBy({ left: scrollStep(), behavior: "smooth" }));

    wrapper.append(prev, trackEl, next);
    return wrapper;
  }

  /**
   * Perform a smooth zoom transition between hierarchy levels.
   */
  async function transitionStage(renderFn, { direction = "in", originEl = null } = {}) {
    cleanupObserver();

    let originStyle = "50% 35%";
    if (originEl) {
      const rect = originEl.getBoundingClientRect();
      const ox = Math.min(95, Math.max(5, ((rect.left + rect.width / 2) / window.innerWidth) * 100));
      const oy = Math.min(85, Math.max(10, ((rect.top + rect.height / 2) / window.innerHeight) * 100));
      originStyle = `${ox.toFixed(1)}% ${oy.toFixed(1)}%`;
    }

    const doRender = () => {
      const shell = document.createElement("div");
      shell.className = `view-shell ${direction === "in" ? "anim-zoom-in" : "anim-zoom-out"}`;
      shell.style.transformOrigin = originStyle;
      renderFn(shell);
      stage.replaceChildren(shell);
      window.scrollTo({ top: 0, behavior: "instant" });
    };

    const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (!reduceMotion && typeof document.startViewTransition === "function") {
      try {
        await document.startViewTransition(doRender).finished;
        return;
      } catch (_) {
        // Fallback below
      }
    }
    doRender();
  }

  // -- URL & History sync ---------------------------------------------------

  function pushUrl() {
    const params = new URLSearchParams();
    if (state.year) params.set("year", state.year);
    if (state.month) params.set("month", state.month);
    if (state.week) params.set("week", state.week);
    const qs = params.toString();
    const url = qs ? `/photos?${qs}` : "/photos";
    window.history.pushState({
      level: state.level,
      year: state.year,
      month: state.month,
      week: state.week,
    }, "", url);
  }

  // -- Header controls & Breadcrumbs ----------------------------------------

  function updateToolbar() {
    const isPhotos = state.level === "photos";
    const isYearsOrMonths = state.level === "years" || state.level === "months";

    btnShuffle.hidden = !isYearsOrMonths;
    layoutToggle.hidden = !(state.level === "years" || state.level === "months" || isPhotos);
    chunkPicker.hidden = !(isPhotos && state.layout === "carousel");
    btnSlideshow.hidden = !(isPhotos && state.currentPhotos.length > 0);

    layoutToggle.querySelectorAll(".seg-btn").forEach((b) => {
      b.classList.toggle("active", b.dataset.layout === state.layout);
    });
    chunkSelect.value = String(state.chunkSize);
  }

  function renderBreadcrumbs() {
    breadcrumbsEl.innerHTML = "";
    const addCrumb = (label, active, onClick) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "crumb" + (active ? " active" : "");
      btn.textContent = label;
      btn.title = label;
      if (!active && onClick) btn.addEventListener("click", onClick);
      breadcrumbsEl.appendChild(btn);
    };
    const addSep = () => {
      const s = document.createElement("span");
      s.className = "crumb-sep";
      s.textContent = "›";
      breadcrumbsEl.appendChild(s);
    };

    addCrumb("Años", state.level === "years", () => openYears({ direction: "out" }));
    if (state.year) {
      addSep();
      addCrumb(String(state.year), state.level === "months", () =>
        openMonths(state.year, { direction: "out" })
      );
    }
    if (state.month) {
      addSep();
      const monthInfo = state.weeksCache.get(`${state.year}-${state.month}`);
      const label = monthInfo ? monthInfo.title : `${state.month}/${state.year}`;
      addCrumb(label, state.level === "weeks", () =>
        openWeeks(state.year, state.month, { direction: "out" })
      );
    }
    if (state.week) {
      addSep();
      addCrumb(state.currentWeekTitle || `Semana ${state.week}`, true);
    }
  }

  // -- Data Fetchers --------------------------------------------------------

  async function fetchYears(forceRefresh = false) {
    if (!forceRefresh && state.yearsCache) return state.yearsCache;
    const res = await fetch(`/api/gallery/years?_=${Date.now()}`);
    const data = await res.json();
    state.yearsCache = data;
    return data;
  }

  async function fetchMonths(year, forceRefresh = false) {
    if (!forceRefresh && state.monthsCache.has(year)) return state.monthsCache.get(year);
    const res = await fetch(`/api/gallery/years/${year}/months?_=${Date.now()}`);
    const data = await res.json();
    state.monthsCache.set(year, data);
    return data;
  }

  async function fetchWeeks(year, month, forceRefresh = false) {
    const key = `${year}-${month}`;
    if (!forceRefresh && state.weeksCache.has(key)) return state.weeksCache.get(key);
    const res = await fetch(`/api/gallery/years/${year}/months/${month}/weeks?_=${Date.now()}`);
    const data = await res.json();
    state.weeksCache.set(key, data);
    return data;
  }

  async function fetchWeekPhotos(year, month, week) {
    const key = `${year}-${month}-${week}`;
    if (state.photosCache.has(key)) return state.photosCache.get(key);
    const res = await fetch(`/api/gallery/years/${year}/months/${month}/weeks/${week}/photos`);
    const data = await res.json();
    state.photosCache.set(key, data);
    return data;
  }

  // -- Level 1: Years View --------------------------------------------------

  async function openYears({ direction = "out", push = true, forceRefresh = false } = {}) {
    state.level = "years";
    state.year = null;
    state.month = null;
    state.week = null;
    state.currentPhotos = [];
    if (push) pushUrl();
    renderBreadcrumbs();
    updateToolbar();

    const data = await fetchYears(forceRefresh);

    await transitionStage((shell) => {
      const header = document.createElement("div");
      header.className = "view-header";
      header.innerHTML = `
        <div>
          <h1 class="view-title">Tus Recuerdos por Año</h1>
          <p class="view-subtitle">
            ${fmtNum(data.total_photos)} fotos · ${fmtNum(data.total_videos)} videos · ${data.years.length} años
          </p>
        </div>
      `;
      shell.appendChild(header);

      const strip = document.createElement("div");
      strip.className = "pill-strip";
      for (const y of data.years) {
        const pill = document.createElement("button");
        pill.type = "button";
        pill.className = "jump-pill";
        pill.textContent = String(y.year);
        pill.addEventListener("click", () => openMonths(y.year, { direction: "in" }));
        strip.appendChild(pill);
      }
      shell.appendChild(strip);

      const container = document.createElement("div");
      container.className = state.layout === "carousel" ? "carousel-track" : "years-grid";

      data.years.forEach((y, idx) => {
        const card = document.createElement("button");
        card.type = "button";
        card.className = "year-card";
        card.innerHTML = `
          ${y.cover_photo_id ? `<img src="${thumbUrl(y.cover_photo_id, 800)}" alt="Portada ${y.year}" loading="${idx < 5 ? "eager" : "lazy"}" decoding="async" ${idx < 3 ? 'fetchpriority="high"' : ""}/>` : ""}
          <div class="card-scrim"></div>
          <div class="year-card-body">
            <div class="year-number">${y.year}</div>
            ${y.cities && y.cities.length ? `<div class="year-cities" title="${y.cities.join(" - ")}">📍 ${y.cities.join(" - ")}</div>` : ""}
            <div class="card-meta-row">
              <span class="meta-chip">${fmtNum(y.photo_count)} fotos</span>
              ${y.video_count ? `<span class="meta-chip video-chip">🎬 ${fmtNum(y.video_count)}</span>` : ""}
              <span class="meta-chip">${y.month_count} ${y.month_count === 1 ? "mes" : "meses"}</span>
            </div>
          </div>
        `;
        card.addEventListener("click", () =>
          openMonths(y.year, { direction: "in", originEl: card })
        );
        container.appendChild(card);
      });

      shell.appendChild(state.layout === "carousel" ? makeCarouselWrapper(container) : container);
    }, { direction });
  }

  // -- Level 2: Months View (Zoom into a Year) ------------------------------

  async function openMonths(year, { direction = "in", originEl = null, push = true, forceRefresh = false } = {}) {
    state.level = "months";
    state.year = Number(year);
    state.month = null;
    state.week = null;
    state.currentPhotos = [];
    if (push) pushUrl();
    renderBreadcrumbs();
    updateToolbar();

    const [yearsData, data] = await Promise.all([fetchYears(), fetchMonths(state.year, forceRefresh)]);
    const yearList = yearsData.years.map((y) => y.year);
    const idx = yearList.indexOf(state.year);
    const newerYear = idx > 0 ? yearList[idx - 1] : null;
    const olderYear = idx >= 0 && idx < yearList.length - 1 ? yearList[idx + 1] : null;

    await transitionStage((shell) => {
      const header = document.createElement("div");
      header.className = "view-header";

      const left = document.createElement("div");
      left.innerHTML = `
        <h1 class="view-title">${state.year}</h1>
        <p class="view-subtitle">
          ${fmtNum(data.total_photos)} fotos${data.total_videos ? ` · ${fmtNum(data.total_videos)} videos` : ""} · ${data.months.length} meses con recuerdos
        </p>
      `;

      const navBtns = document.createElement("div");
      navBtns.className = "header-nav-btns";

      const backBtn = document.createElement("button");
      backBtn.type = "button";
      backBtn.className = "ghost-btn";
      backBtn.textContent = "← Todos los años";
      backBtn.addEventListener("click", () => openYears({ direction: "out" }));
      navBtns.appendChild(backBtn);

      if (olderYear) {
        const b = document.createElement("button");
        b.type = "button";
        b.className = "ghost-btn";
        b.textContent = `‹ ${olderYear}`;
        b.addEventListener("click", () => openMonths(olderYear, { direction: "in" }));
        navBtns.appendChild(b);
      }
      if (newerYear) {
        const b = document.createElement("button");
        b.type = "button";
        b.className = "ghost-btn";
        b.textContent = `${newerYear} ›`;
        b.addEventListener("click", () => openMonths(newerYear, { direction: "in" }));
        navBtns.appendChild(b);
      }

      header.append(left, navBtns);
      shell.appendChild(header);

      const container = document.createElement("div");
      container.className = state.layout === "carousel" ? "carousel-track" : "months-grid";

      data.months.forEach((m, i) => {
        const card = document.createElement("button");
        card.type = "button";
        card.className = "month-card";
        const extraPreviews = (m.preview_ids || []).filter((pid) => pid !== m.cover_photo_id).slice(0, 3);
        card.innerHTML = `
          <div class="month-cover">
            ${m.cover_photo_id ? `<img src="${thumbUrl(m.cover_photo_id, 800)}" alt="${m.title}" loading="${i < 6 ? "eager" : "lazy"}" decoding="async"/>` : ""}
            ${extraPreviews.length ? `
              <div class="month-mini-strip">
                ${extraPreviews.map((pid) => `<img src="${thumbUrl(pid, 400)}" alt="" loading="lazy" decoding="async"/>`).join("")}
              </div>
            ` : ""}
          </div>
          <div class="month-info">
            <div class="month-title">${formatTitleWithCitiesHtml(m.base_title || m.title, m.cities)}</div>
            <div class="month-sub">
              <span>${fmtNum(m.photo_count)} fotos</span>
              <span>· ${m.weeks_count} ${m.weeks_count === 1 ? "semana" : "semanas"}</span>
              ${m.video_count ? `<span>· 🎬 ${m.video_count}</span>` : ""}
            </div>
          </div>
        `;
        card.addEventListener("click", () =>
          openWeeks(state.year, m.month, { direction: "in", originEl: card })
        );
        container.appendChild(card);
      });

      shell.appendChild(state.layout === "carousel" ? makeCarouselWrapper(container) : container);
    }, { direction, originEl });
  }

  // -- Level 3: Weeks View (Zoom into a Month) ------------------------------

  async function openWeeks(year, month, { direction = "in", originEl = null, push = true } = {}) {
    state.level = "weeks";
    state.year = Number(year);
    state.month = Number(month);
    state.week = null;
    state.currentPhotos = [];

    const [monthsData, data] = await Promise.all([
      fetchMonths(state.year),
      fetchWeeks(state.year, state.month),
    ]);

    if (push) pushUrl();
    renderBreadcrumbs();
    updateToolbar();

    const mList = monthsData.months.map((m) => m.month);
    const mIdx = mList.indexOf(state.month);
    const prevMonth = mIdx > 0 ? monthsData.months[mIdx - 1] : null;
    const nextMonth = mIdx >= 0 && mIdx < mList.length - 1 ? monthsData.months[mIdx + 1] : null;

    await transitionStage((shell) => {
      const header = document.createElement("div");
      header.className = "view-header";

      const totalWeekPhotos = data.weeks.reduce((acc, w) => acc + w.photo_count, 0);
      const left = document.createElement("div");
      left.innerHTML = `
        <h1 class="view-title">${formatTitleWithCitiesHtml(data.base_title || data.title, data.cities)}</h1>
        <p class="view-subtitle">
          ${fmtNum(totalWeekPhotos)} fotos en ${data.weeks.length} ${data.weeks.length === 1 ? "semana" : "semanas"}
          ${data.videos.length ? ` · ${data.videos.length} ${data.videos.length === 1 ? "video" : "videos"}` : ""}
        </p>
      `;

      const navBtns = document.createElement("div");
      navBtns.className = "header-nav-btns";

      const backBtn = document.createElement("button");
      backBtn.type = "button";
      backBtn.className = "ghost-btn";
      backBtn.textContent = `← Meses de ${state.year}`;
      backBtn.addEventListener("click", () => openMonths(state.year, { direction: "out" }));
      navBtns.appendChild(backBtn);

      const locMonthBtn = document.createElement("button");
      locMonthBtn.type = "button";
      locMonthBtn.className = "loc-edit-btn";
      locMonthBtn.textContent = data.cities && data.cities.length ? "📍 Editar lugar" : "📍 Añadir lugar";
      locMonthBtn.addEventListener("click", () =>
        promptEditLocation({
          year: state.year,
          month: state.month,
          week: 0,
          currentLabel: data.custom_location || (data.cities || []).join(" - "),
          titleHint: data.base_title || data.title,
        })
      );
      navBtns.appendChild(locMonthBtn);

      if (prevMonth) {
        const b = document.createElement("button");
        b.type = "button";
        b.className = "ghost-btn";
        b.textContent = `‹ ${prevMonth.name}`;
        b.addEventListener("click", () => openWeeks(state.year, prevMonth.month, { direction: "in" }));
        navBtns.appendChild(b);
      }
      if (nextMonth) {
        const b = document.createElement("button");
        b.type = "button";
        b.className = "ghost-btn";
        b.textContent = `${nextMonth.name} ›`;
        b.addEventListener("click", () => openWeeks(state.year, nextMonth.month, { direction: "in" }));
        navBtns.appendChild(b);
      }

      header.append(left, navBtns);
      shell.appendChild(header);

      const stack = document.createElement("div");
      stack.className = "weeks-stack";

      for (const w of data.weeks) {
        const panel = document.createElement("section");
        panel.className = "week-panel";

        const pHead = document.createElement("div");
        pHead.className = "week-panel-header";

        const titleBtn = document.createElement("button");
        titleBtn.type = "button";
        titleBtn.className = "week-title-btn";
        titleBtn.innerHTML = `
          <span>${formatWeekTitleHtml(w.base_title || w.title, w.cities)}</span>
          <span class="week-count-badge">${fmtNum(w.photo_count)} fotos</span>
        `;
        titleBtn.addEventListener("click", () =>
          openWeekPhotos(state.year, state.month, w.week, { direction: "in", originEl: panel })
        );

        const rightActions = document.createElement("div");
        rightActions.className = "week-panel-actions";

        const locWeekBtn = document.createElement("button");
        locWeekBtn.type = "button";
        locWeekBtn.className = "loc-edit-btn";
        locWeekBtn.textContent = w.cities && w.cities.length ? "📍 Editar" : "📍 Lugar";
        locWeekBtn.title = "Añadir o cambiar lugar de esta semana";
        locWeekBtn.addEventListener("click", (e) => {
          e.stopPropagation();
          promptEditLocation({
            year: state.year,
            month: state.month,
            week: w.week,
            currentLabel: w.custom_location || (w.cities || []).join(" - "),
            titleHint: w.base_title || w.title,
          });
        });

        const openBtn = document.createElement("button");
        openBtn.type = "button";
        openBtn.className = "accent-btn";
        openBtn.textContent = "Abrir carrusel →";
        openBtn.addEventListener("click", () =>
          openWeekPhotos(state.year, state.month, w.week, { direction: "in", originEl: panel })
        );

        rightActions.append(locWeekBtn, openBtn);
        pHead.append(titleBtn, rightActions);
        panel.appendChild(pHead);

        const strip = document.createElement("div");
        strip.className = "week-preview-strip";

        w.preview_ids.forEach((pid, pIdx) => {
          const tile = document.createElement("button");
          tile.type = "button";
          tile.className = "week-preview-tile";
          const isLastWithMore = pIdx === w.preview_ids.length - 1 && w.photo_count > w.preview_ids.length;
          tile.innerHTML = `
            <img src="${thumbUrl(pid, 400)}" alt="" loading="lazy" decoding="async"/>
            ${isLastWithMore ? `<div class="week-more-overlay">+${fmtNum(w.photo_count - w.preview_ids.length)} más</div>` : ""}
          `;
          tile.addEventListener("click", () =>
            openWeekPhotos(state.year, state.month, w.week, {
              direction: "in",
              originEl: tile,
              openPhotoId: isLastWithMore ? null : pid,
            })
          );
          strip.appendChild(tile);
        });

        panel.appendChild(strip);
        stack.appendChild(panel);
      }

      shell.appendChild(stack);

      // Videos Carousel with frame preview at t=1.0s
      if (data.videos && data.videos.length > 0) {
        const vSec = document.createElement("section");
        vSec.className = "videos-section";
        vSec.innerHTML = `<h2>🎬 Videos de ${data.title} (${data.videos.length})</h2>`;

        const track = document.createElement("div");
        track.className = "carousel-track";

        const vObserver = new IntersectionObserver(
          (entries) => {
            for (const entry of entries) {
              if (!entry.isIntersecting) continue;
              const img = entry.target;
              vObserver.unobserve(img);
              const vidId = Number(img.dataset.videoId);
              img.addEventListener("load", () => img.classList.add("loaded"), { once: true });
              img.addEventListener("error", () => { img.hidden = true; }, { once: true });
              img.src = `/api/video/${vidId}/thumb`;
            }
          },
          { rootMargin: "300px" }
        );
        state.activeObserver = vObserver;

        for (const v of data.videos) {
          const vCard = document.createElement("button");
          vCard.type = "button";
          vCard.className = "video-card";
          vCard.innerHTML = `
            <div class="video-thumb-wrap">
              <img data-video-id="${v.id}" alt="Vista previa ${v.filename}" decoding="async"/>
              <span class="video-play-badge" aria-hidden="true">▶</span>
              <span class="video-dur-pill">${formatDuration(v.duration)}</span>
            </div>
            <div class="video-card-body">
              <span class="video-name" title="${v.filename}">${v.filename}</span>
              <span class="video-meta">${v.date_taken || ""}</span>
            </div>
          `;
          vObserver.observe(vCard.querySelector("img"));
          vCard.addEventListener("click", () => openVideoModal(v));
          track.appendChild(vCard);
        }
        vSec.appendChild(makeCarouselWrapper(track));
        shell.appendChild(vSec);
      }
    }, { direction, originEl });
  }

  // -- Level 4: Week Photos View (Max 15 photos per carousel + Grid) --------

  async function openWeekPhotos(
    year,
    month,
    week,
    { direction = "in", originEl = null, push = true, openPhotoId = null } = {}
  ) {
    state.level = "photos";
    state.year = Number(year);
    state.month = Number(month);
    state.week = Number(week);

    const [weeksData, data] = await Promise.all([
      fetchWeeks(state.year, state.month),
      fetchWeekPhotos(state.year, state.month, state.week),
    ]);

    state.currentPhotos = data.photos || [];
    state.currentWeekTitle = data.title;

    if (push) pushUrl();
    renderBreadcrumbs();
    updateToolbar();

    const wList = weeksData.weeks.map((w) => w.week);
    const wIdx = wList.indexOf(state.week);
    const prevWeek = wIdx > 0 ? weeksData.weeks[wIdx - 1] : null;
    const nextWeek = wIdx >= 0 && wIdx < wList.length - 1 ? weeksData.weeks[wIdx + 1] : null;

    await transitionStage((shell) => {
      const header = document.createElement("div");
      header.className = "view-header";

      const left = document.createElement("div");
      left.innerHTML = `
        <h1 class="view-title">${formatWeekTitleHtml(data.base_title || data.title, data.cities)}</h1>
        <p class="view-subtitle">
          ${fmtNum(data.photo_count)} ${data.photo_count === 1 ? "foto" : "fotos"}
          ${state.layout === "carousel" && data.photo_count > state.chunkSize
            ? ` · divididas en ${Math.ceil(data.photo_count / state.chunkSize)} carruseles (máx. ${state.chunkSize} por carrusel)`
            : ""}
        </p>
      `;

      const navBtns = document.createElement("div");
      navBtns.className = "header-nav-btns";

      const backBtn = document.createElement("button");
      backBtn.type = "button";
      backBtn.className = "ghost-btn";
      backBtn.textContent = `← ${weeksData.base_title || weeksData.title}`;
      backBtn.addEventListener("click", () => openWeeks(state.year, state.month, { direction: "out" }));
      navBtns.appendChild(backBtn);

      const locBtn = document.createElement("button");
      locBtn.type = "button";
      locBtn.className = "loc-edit-btn";
      locBtn.textContent = data.cities && data.cities.length ? "📍 Editar lugar" : "📍 Añadir lugar";
      locBtn.addEventListener("click", () =>
        promptEditLocation({
          year: state.year,
          month: state.month,
          week: state.week,
          currentLabel: data.custom_location || (data.cities || []).join(" - "),
          titleHint: data.base_title || data.title,
        })
      );
      navBtns.appendChild(locBtn);

      if (prevWeek) {
        const b = document.createElement("button");
        b.type = "button";
        b.className = "ghost-btn";
        b.textContent = `‹ Semana ${prevWeek.week}`;
        b.addEventListener("click", () => openWeekPhotos(state.year, state.month, prevWeek.week, { direction: "in" }));
        navBtns.appendChild(b);
      }
      if (nextWeek) {
        const b = document.createElement("button");
        b.type = "button";
        b.className = "ghost-btn";
        b.textContent = `Semana ${nextWeek.week} ›`;
        b.addEventListener("click", () => openWeekPhotos(state.year, state.month, nextWeek.week, { direction: "in" }));
        navBtns.appendChild(b);
      }

      header.append(left, navBtns);
      shell.appendChild(header);

      if (!state.currentPhotos.length) {
        shell.insertAdjacentHTML("beforeend", `<div class="empty-state"><p>No hay fotos en esta semana.</p></div>`);
        return;
      }

      if (state.layout === "grid") {
        renderPhotosGrid(shell, state.currentPhotos);
      } else {
        renderChunkedCarousels(shell, state.currentPhotos);
      }
    }, { direction, originEl });

    if (openPhotoId) {
      const targetIdx = state.currentPhotos.findIndex((p) => p.id === openPhotoId);
      if (targetIdx >= 0) openLightbox(targetIdx);
    }
  }

  function createPhotoTile(photo, globalIndex) {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "photo-tile";

    const img = document.createElement("img");
    img.src = thumbUrl(photo.id, 400);
    img.alt = photo.filename || `Foto ${globalIndex + 1}`;
    img.loading = "lazy";
    img.decoding = "async";
    img.addEventListener("load", () => img.classList.add("loaded"), { once: true });
    if (img.complete) img.classList.add("loaded");

    const cap = document.createElement("span");
    cap.className = "photo-tile-caption";
    cap.innerHTML = `<span>${shortDayEs(photo.date_taken)}</span><span>#${globalIndex + 1}</span>`;

    btn.append(img, cap);
    btn.addEventListener("click", () => openLightbox(globalIndex));
    return btn;
  }

  function renderChunkedCarousels(shell, photos) {
    const chunkSize = Math.min(15, state.chunkSize);
    const chunks = [];
    for (let i = 0; i < photos.length; i += chunkSize) {
      chunks.push({ start: i, items: photos.slice(i, i + chunkSize) });
    }

    if (chunks.length > 1) {
      const jumpStrip = document.createElement("div");
      jumpStrip.className = "pill-strip";
      chunks.forEach((c, cIdx) => {
        const pill = document.createElement("button");
        pill.type = "button";
        pill.className = "jump-pill";
        pill.textContent = `Carrusel ${cIdx + 1} (${c.start + 1}–${c.start + c.items.length})`;
        pill.addEventListener("click", () => {
          const target = document.getElementById(`chunk-${cIdx}`);
          if (target) target.scrollIntoView({ behavior: "smooth", block: "start" });
        });
        jumpStrip.appendChild(pill);
      });
      shell.appendChild(jumpStrip);
    }

    const observer = new IntersectionObserver(
      (entries) => {
        for (const entry of entries) {
          if (!entry.isIntersecting) continue;
          const sec = entry.target;
          if (sec.dataset.mounted === "1") continue;
          sec.dataset.mounted = "1";
          observer.unobserve(sec);
          const idx = Number(sec.dataset.chunkIndex);
          mountCarouselChunk(sec, chunks[idx]);
        }
      },
      { rootMargin: "450px 0px" }
    );
    state.activeObserver = observer;

    chunks.forEach((chunk, cIdx) => {
      const sec = document.createElement("section");
      sec.className = "carousel-chunk";
      sec.id = `chunk-${cIdx}`;
      sec.dataset.chunkIndex = String(cIdx);
      sec.dataset.mounted = "0";

      const firstDate = shortDayEs(chunk.items[0]?.date_taken);
      const lastDate = shortDayEs(chunk.items[chunk.items.length - 1]?.date_taken);
      const dateSpan = firstDate === lastDate ? firstDate : `${firstDate} – ${lastDate}`;

      const head = document.createElement("div");
      head.className = "chunk-header";
      head.innerHTML = `
        <div class="chunk-title">
          <span>${chunks.length > 1 ? `Carrusel ${cIdx + 1} · ` : ""}Fotos ${chunk.start + 1}–${chunk.start + chunk.items.length}</span>
          ${dateSpan ? `<span class="chunk-dates">${dateSpan}</span>` : ""}
        </div>
      `;

      const playChunkBtn = document.createElement("button");
      playChunkBtn.type = "button";
      playChunkBtn.className = "ghost-btn";
      playChunkBtn.textContent = "Ver desde aquí ↗";
      playChunkBtn.addEventListener("click", () => openLightbox(chunk.start));
      head.appendChild(playChunkBtn);

      const placeholder = document.createElement("div");
      placeholder.className = "chunk-placeholder";
      const skelCount = Math.min(6, chunk.items.length);
      for (let s = 0; s < skelCount; s++) {
        const box = document.createElement("div");
        box.className = "skel-box";
        placeholder.appendChild(box);
      }

      sec.append(head, placeholder);
      shell.appendChild(sec);

      if (cIdx < 2) {
        sec.dataset.mounted = "1";
        mountCarouselChunk(sec, chunk);
      } else {
        observer.observe(sec);
      }
    });
  }

  function mountCarouselChunk(sec, chunk) {
    const track = document.createElement("div");
    track.className = "carousel-track";
    chunk.items.forEach((photo, localIdx) => {
      track.appendChild(createPhotoTile(photo, chunk.start + localIdx));
    });
    const wrapper = makeCarouselWrapper(track);
    const placeholder = sec.querySelector(".chunk-placeholder");
    if (placeholder) placeholder.replaceWith(wrapper);
    else sec.appendChild(wrapper);
  }

  function renderPhotosGrid(shell, photos) {
    const grid = document.createElement("div");
    grid.className = "photos-grid";
    const BATCH = 60;
    let rendered = 0;

    function appendBatch() {
      const frag = document.createDocumentFragment();
      const end = Math.min(rendered + BATCH, photos.length);
      for (let i = rendered; i < end; i++) {
        frag.appendChild(createPhotoTile(photos[i], i));
      }
      grid.appendChild(frag);
      rendered = end;
    }

    appendBatch();
    shell.appendChild(grid);

    if (rendered < photos.length) {
      const sentinel = document.createElement("div");
      sentinel.style.height = "1px";
      shell.appendChild(sentinel);
      const observer = new IntersectionObserver(
        (entries) => {
          if (entries[0].isIntersecting) {
            appendBatch();
            if (rendered >= photos.length) {
              observer.disconnect();
              sentinel.remove();
            }
          }
        },
        { rootMargin: "500px 0px" }
      );
      observer.observe(sentinel);
      state.activeObserver = observer;
    }
  }

  // -- Fullscreen Lightbox Carousel -----------------------------------------

  function openLightbox(index) {
    if (!state.currentPhotos.length) return;
    state.lbIndex = Math.max(0, Math.min(index, state.currentPhotos.length - 1));
    state.lbZoomed = false;
    lbImg.classList.remove("zoomed");
    lbImg.style.transformOrigin = "50% 50%";

    if (!lightbox.open) lightbox.showModal();
    renderLightboxPhoto();
  }

  function closeLightbox() {
    stopSlideshow();
    if (lightbox.open) lightbox.close();
  }

  function renderLightboxPhoto() {
    const photos = state.currentPhotos;
    const p = photos[state.lbIndex];
    if (!p) return;

    state.lbZoomed = false;
    lbImg.classList.remove("zoomed");
    lbImg.style.transformOrigin = "50% 50%";
    lbZoom.classList.remove("active");

    lbCounter.textContent = `${state.lbIndex + 1} / ${photos.length}`;
    lbDate.textContent = formatDateEs(p.date_taken) + (p.city ? ` · 📍 ${p.city}` : "");
    lbDims.textContent = p.width && p.height ? `${p.width} × ${p.height}` : "";
    lbDownload.href = `/api/photo/${p.id}/full?download=1`;

    lbSpinner.hidden = false;
    lbImg.style.opacity = "0.25";
    const targetSrc = thumbUrl(p.id, 1600);
    const loader = new Image();
    loader.onload = () => {
      if (state.currentPhotos[state.lbIndex]?.id !== p.id) return;
      lbImg.src = targetSrc;
      lbImg.alt = p.filename || "";
      lbImg.style.opacity = "1";
      lbSpinner.hidden = true;
    };
    loader.onerror = () => {
      lbSpinner.hidden = true;
      lbImg.style.opacity = "1";
    };
    loader.src = targetSrc;

    [-1, 1, 2].forEach((offset) => {
      const nIdx = (state.lbIndex + offset + photos.length) % photos.length;
      if (photos[nIdx]) {
        const pre = new Image();
        pre.src = thumbUrl(photos[nIdx].id, 1600);
      }
    });

    renderFilmstrip();
  }

  function renderFilmstrip() {
    const photos = state.currentPhotos;
    const radius = 12;
    const start = Math.max(0, state.lbIndex - radius);
    const end = Math.min(photos.length, state.lbIndex + radius + 1);

    const frag = document.createDocumentFragment();
    for (let i = start; i < end; i++) {
      const item = photos[i];
      const b = document.createElement("button");
      b.type = "button";
      b.className = "lb-thumb" + (i === state.lbIndex ? " active" : "");
      b.innerHTML = `<img src="${thumbUrl(item.id, 400)}" alt="" loading="lazy"/>`;
      b.addEventListener("click", () => {
        state.lbIndex = i;
        renderLightboxPhoto();
      });
      frag.appendChild(b);
    }
    lbFilmstrip.replaceChildren(frag);
    const activeThumb = lbFilmstrip.querySelector(".lb-thumb.active");
    if (activeThumb) {
      activeThumb.scrollIntoView({ behavior: "smooth", inline: "center", block: "nearest" });
    }
  }

  function stepLightbox(delta) {
    if (!state.currentPhotos.length) return;
    state.lbIndex = (state.lbIndex + delta + state.currentPhotos.length) % state.currentPhotos.length;
    renderLightboxPhoto();
    if (state.slideshowTimer) restartSlideshowBar();
  }

  function toggleZoom(event) {
    state.lbZoomed = !state.lbZoomed;
    lbImg.classList.toggle("zoomed", state.lbZoomed);
    lbZoom.classList.toggle("active", state.lbZoomed);
    if (state.lbZoomed && event && event.clientX) {
      const rect = lbImg.getBoundingClientRect();
      const x = ((event.clientX - rect.left) / rect.width) * 100;
      const y = ((event.clientY - rect.top) / rect.height) * 100;
      lbImg.style.transformOrigin = `${x.toFixed(1)}% ${y.toFixed(1)}%`;
    } else {
      lbImg.style.transformOrigin = "50% 50%";
    }
  }

  const SLIDE_MS = 3500;
  function restartSlideshowBar() {
    lbProgress.style.transition = "none";
    lbProgress.style.width = "0%";
    void lbProgress.offsetWidth;
    lbProgress.style.transition = `width ${SLIDE_MS}ms linear`;
    lbProgress.style.width = "100%";
  }

  function startSlideshow() {
    if (state.slideshowTimer) return;
    lbPlay.classList.add("active");
    lbPlay.textContent = "⏸ Pausar";
    restartSlideshowBar();
    state.slideshowTimer = setInterval(() => {
      stepLightbox(1);
    }, SLIDE_MS);
  }

  function stopSlideshow() {
    if (state.slideshowTimer) {
      clearInterval(state.slideshowTimer);
      state.slideshowTimer = null;
    }
    lbPlay.classList.remove("active");
    lbPlay.textContent = "▶ Presentación";
    lbProgress.style.transition = "none";
    lbProgress.style.width = "0%";
  }

  function toggleSlideshow() {
    if (state.slideshowTimer) stopSlideshow();
    else startSlideshow();
  }

  // -- Video Modal ----------------------------------------------------------

  function openVideoModal(video) {
    vmTitle.textContent = `${video.filename} · ${video.date_taken || ""} (${formatDuration(video.duration)})`;
    vmPlayer.src = `/api/video/${video.id}/stream`;
    videoModal.showModal();
    vmPlayer.play().catch(() => {});
  }

  function closeVideoModal() {
    vmPlayer.pause();
    vmPlayer.removeAttribute("src");
    vmPlayer.load();
    if (videoModal.open) videoModal.close();
  }

  // -- Event Listeners ------------------------------------------------------

  function applyTheme(theme) {
    document.documentElement.setAttribute("data-theme", theme);
    themeIcon.textContent = theme === "dark" ? "☀️" : "🌙";
    localStorage.setItem("gallery_theme", theme);
  }
  applyTheme(localStorage.getItem("gallery_theme") || "dark");
  btnTheme.addEventListener("click", () => {
    const cur = document.documentElement.getAttribute("data-theme") || "dark";
    applyTheme(cur === "dark" ? "light" : "dark");
  });

  document.getElementById("brand-home").addEventListener("click", (e) => {
    e.preventDefault();
    openYears({ direction: "out" });
  });

  btnShuffle.addEventListener("click", () => {
    if (state.level === "years") openYears({ direction: "in", push: false, forceRefresh: true });
    else if (state.level === "months" && state.year) {
      openMonths(state.year, { direction: "in", push: false, forceRefresh: true });
    }
  });

  layoutToggle.addEventListener("click", (e) => {
    const btn = e.target.closest(".seg-btn");
    if (!btn || btn.dataset.layout === state.layout) return;
    state.layout = btn.dataset.layout;
    localStorage.setItem("gallery_layout", state.layout);
    updateToolbar();
    if (state.level === "years") openYears({ direction: "in", push: false });
    else if (state.level === "months") openMonths(state.year, { direction: "in", push: false });
    else if (state.level === "photos") openWeekPhotos(state.year, state.month, state.week, { direction: "in", push: false });
  });

  chunkSelect.addEventListener("change", () => {
    state.chunkSize = Math.min(15, Math.max(1, Number(chunkSelect.value) || 15));
    localStorage.setItem("gallery_chunk", String(state.chunkSize));
    if (state.level === "photos") {
      openWeekPhotos(state.year, state.month, state.week, { direction: "in", push: false });
    }
  });

  btnSlideshow.addEventListener("click", () => {
    openLightbox(0);
    startSlideshow();
  });

  lbPrev.addEventListener("click", () => stepLightbox(-1));
  lbNext.addEventListener("click", () => stepLightbox(1));
  lbClose.addEventListener("click", closeLightbox);
  lbPlay.addEventListener("click", toggleSlideshow);
  lbZoom.addEventListener("click", (e) => toggleZoom(e));
  lbImg.addEventListener("click", (e) => toggleZoom(e));
  lbImg.addEventListener("mousemove", (e) => {
    if (!state.lbZoomed) return;
    const rect = lbImg.getBoundingClientRect();
    const x = Math.max(0, Math.min(100, ((e.clientX - rect.left) / rect.width) * 100));
    const y = Math.max(0, Math.min(100, ((e.clientY - rect.top) / rect.height) * 100));
    lbImg.style.transformOrigin = `${x.toFixed(1)}% ${y.toFixed(1)}%`;
  });
  lightbox.addEventListener("cancel", (e) => {
    e.preventDefault();
    closeLightbox();
  });
  lightbox.addEventListener("click", (e) => {
    if (e.target === lightbox || e.target === lbCanvas) closeLightbox();
  });

  let touchStartX = null;
  lbCanvas.addEventListener("touchstart", (e) => {
    if (e.touches.length === 1) touchStartX = e.touches[0].clientX;
  }, { passive: true });
  lbCanvas.addEventListener("touchend", (e) => {
    if (touchStartX === null) return;
    const dx = e.changedTouches[0].clientX - touchStartX;
    touchStartX = null;
    if (Math.abs(dx) > 45) stepLightbox(dx < 0 ? 1 : -1);
  }, { passive: true });

  document.addEventListener("keydown", (e) => {
    if (videoModal.open && e.key === "Escape") {
      closeVideoModal();
      return;
    }
    if (!lightbox.open) return;
    if (e.key === "ArrowRight") { e.preventDefault(); stepLightbox(1); }
    else if (e.key === "ArrowLeft") { e.preventDefault(); stepLightbox(-1); }
    else if (e.key === "Escape") { e.preventDefault(); closeLightbox(); }
    else if (e.key === " ") { e.preventDefault(); toggleSlideshow(); }
    else if (e.key.toLowerCase() === "z") { e.preventDefault(); toggleZoom(); }
  });

  vmClose.addEventListener("click", closeVideoModal);
  videoModal.addEventListener("cancel", (e) => {
    e.preventDefault();
    closeVideoModal();
  });
  videoModal.addEventListener("click", (e) => {
    if (e.target === videoModal) closeVideoModal();
  });

  window.addEventListener("popstate", (e) => {
    const s = e.state;
    if (!s || s.level === "years") openYears({ direction: "out", push: false });
    else if (s.level === "months") openMonths(s.year, { direction: "out", push: false });
    else if (s.level === "weeks") openWeeks(s.year, s.month, { direction: "out", push: false });
    else if (s.level === "photos") openWeekPhotos(s.year, s.month, s.week, { direction: "out", push: false });
  });

  // -- Bootstrap from URL query params --------------------------------------

  const init = window.__INITIAL_STATE__ || {};
  if (init.year && init.month && init.week) {
    openWeekPhotos(init.year, init.month, init.week, { direction: "in", push: false });
  } else if (init.year && init.month) {
    openWeeks(init.year, init.month, { direction: "in", push: false });
  } else if (init.year) {
    openMonths(init.year, { direction: "in", push: false });
  } else {
    openYears({ direction: "in", push: false });
  }
})();
