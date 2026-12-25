const STORAGE_KEY = "proposal-workspace-layout";
const DEFAULTS = { chat: 330, pages: 180 };
const LIMITS = { chat: [224, 560], pages: [132, 350] };
const DOCUMENT_MINIMUM = 436;
const DIVIDERS_WIDTH = 20;
const MINIMUM_WIDTH = LIMITS.chat[0] + LIMITS.pages[0] + DOCUMENT_MINIMUM + DIVIDERS_WIDTH;
const clamp = (value, min, max) => Math.min(max, Math.max(min, value));

function loadWidths() {
  try {
    const saved = JSON.parse(localStorage.getItem(STORAGE_KEY)) || {};
    return {
      chat: clamp(Number(saved.chat) || DEFAULTS.chat, ...LIMITS.chat),
      pages: clamp(Number(saved.pages) || DEFAULTS.pages, ...LIMITS.pages),
    };
  } catch {
    return { ...DEFAULTS };
  }
}

export function connectLayout() {
  const columns = document.querySelector(".workspace-columns");
  const scroller = columns.parentElement;
  const dividers = [...columns.querySelectorAll("[data-divider]")];
  let preferred = loadWidths();
  let widths;

  function available() {
    return Math.max(scroller.clientWidth, MINIMUM_WIDTH) - DOCUMENT_MINIMUM - DIVIDERS_WIDTH;
  }

  function maximum(side) {
    const other = side === "chat" ? "pages" : "chat";
    return Math.min(LIMITS[side][1], available() - widths[other]);
  }

  function render() {
    const room = available();
    const [chatMin] = LIMITS.chat;
    const [pagesMin] = LIMITS.pages;
    const slack = room - chatMin - pagesMin;
    const chatExtra = preferred.chat - chatMin;
    const pagesExtra = preferred.pages - pagesMin;
    const scale = chatExtra + pagesExtra > slack ? slack / (chatExtra + pagesExtra) : 1;
    widths = {
      chat: chatMin + Math.floor(chatExtra * scale),
      pages: pagesMin + Math.floor(pagesExtra * scale),
    };
    columns.style.setProperty("--chat-width", widths.chat + "px");
    columns.style.setProperty("--pages-width", widths.pages + "px");
    for (const divider of dividers) {
      const side = divider.dataset.divider;
      divider.setAttribute("aria-valuemin", LIMITS[side][0]);
      divider.setAttribute("aria-valuemax", maximum(side));
      divider.setAttribute("aria-valuenow", widths[side]);
    }
  }

  function persist() {
    try { localStorage.setItem(STORAGE_KEY, JSON.stringify(preferred)); } catch { /* Resizing still works. */ }
  }

  function resize(side, value) {
    preferred = { ...widths, [side]: clamp(value, LIMITS[side][0], maximum(side)) };
    render();
  }

  for (const divider of dividers) {
    const side = divider.dataset.divider;
    const direction = side === "chat" ? 1 : -1;
    let drag;

    divider.addEventListener("pointerdown", (event) => {
      if (event.button !== 0) return;
      drag = { pointer: event.pointerId, start: event.clientX, width: widths[side] };
      divider.setPointerCapture(event.pointerId);
      columns.classList.add("resizing");
      event.preventDefault();
    });
    divider.addEventListener("pointermove", (event) => {
      if (drag?.pointer === event.pointerId) resize(side, drag.width + direction * (event.clientX - drag.start));
    });
    divider.addEventListener("lostpointercapture", () => {
      drag = null;
      columns.classList.remove("resizing");
      persist();
    });
    divider.addEventListener("keydown", (event) => {
      const values = {
        ArrowLeft: widths[side] - direction * 16,
        ArrowRight: widths[side] + direction * 16,
        Home: LIMITS[side][0],
        End: maximum(side),
      };
      if (!Object.hasOwn(values, event.key)) return;
      event.preventDefault();
      resize(side, values[event.key]);
      persist();
    });
  }

  document.querySelector("#reset-layout").addEventListener("click", () => {
    preferred = { ...DEFAULTS };
    render();
    persist();
  });
  new ResizeObserver(render).observe(scroller);
  render();
}
