// Lists everything a visitor can really see: text, controls and images.
// "Really" means that it has a size, is not transparent, and that a click in its middle hits it.
() => {
  const squeeze = (text) => (text ?? "").replace(/\s+/g, " ").trim();
  const paint = document.createElement("canvas").getContext("2d", { willReadFrequently: true });
  const rgba = (color) => {
    paint.clearRect(0, 0, 1, 1);
    paint.fillStyle = "#000";
    paint.fillStyle = color;
    paint.fillRect(0, 0, 1, 1);
    const [r, g, b, a] = paint.getImageData(0, 0, 1, 1).data;
    return [r, g, b, a / 255];
  };
  const opacity = (element) => {
    let total = 1;
    for (let e = element; e; e = e.parentElement) total *= Number(getComputedStyle(e).opacity);
    return total;
  };
  const region = (element) => {
    if (element.closest("main, [role=main]")) return "main";
    if (element.closest("nav, aside, [role=navigation], [role=complementary]")) return "around";
    if (element.closest("[role=banner], [role=contentinfo]")) return "around";
    const edge = element.closest("header, footer");
    return edge && !edge.parentElement.closest("article, section") ? "around" : "loose";
  };
  // Returns the box in page coordinates, or null when nobody can see or reach it.
  const reach = (element, getBox) => {
    if (!element.checkVisibility({ opacityProperty: true, visibilityProperty: true })) return null;
    if (opacity(element) < 0.05) return null;
    element.scrollIntoView({ block: "center", inline: "nearest", behavior: "instant" });
    const box = getBox();
    if (!box || box.width < 2 || box.height < 2) return null;
    const hit = document.elementFromPoint(box.x + box.width / 2, box.y + box.height / 2);
    if (!hit || !(hit === element || element.contains(hit))) return null;
    return [box.x + scrollX, box.y + scrollY, box.width, box.height];
  };
  const items = [];
  const add = (kind, element, key, label, box, more = {}) =>
    items.push({
      kind, key, label: label.slice(0, 80), region: region(element), box,
      is_heading: Boolean(element.closest("h1, [role=heading][aria-level='1']")), ...more,
    });

  const SKIP = "script, style, noscript, template, title";
  for (const element of document.body.querySelectorAll("*")) {
    if (element.matches(SKIP)) continue;
    const texts = [...element.childNodes].filter((n) => n.nodeType === 3 && squeeze(n.data));
    if (texts.length) {
      const text = squeeze(texts.map((n) => n.data).join(""));
      const boxes = () => texts.flatMap((node) => {
        const range = document.createRange();
        range.selectNodeContents(node);
        return [...range.getClientRects()].filter((r) => r.width >= 1 && r.height >= 1);
      });
      const box = reach(element, () => boxes()[0]);
      if (box) {
        const style = getComputedStyle(element);
        const [r, g, b, a] = rgba(style.webkitTextFillColor);
        add("text", element, text, text, box, {
          size: parseFloat(style.fontSize), weight: Number(style.fontWeight),
          color: [r, g, b, a * opacity(element)],
          lines: boxes().map((r) => [r.x + scrollX, r.y + scrollY, r.width, r.height]),
        });
      }
    }
    if (element.matches("a[href], button, input, select, textarea, summary, [role=button], [role=link], [contenteditable=true]")) {
      const inner = [...element.querySelectorAll("img[alt]")].map((image) => image.alt).join(" ");
      const name = squeeze(element.innerText) || squeeze(inner);
      const target = element.getAttribute("href") ?? element.getAttribute("type") ?? "";
      const state = element.disabled || element.ariaDisabled === "true" ? " (disabled)" : "";
      const box = reach(element, () => element.getClientRects()[0]);
      const tag = element.tagName.toLowerCase();
      if (box) add("control", element, `${tag} ${name} ${target}${state}`, name || `${tag} ${target}`, box);
    }
    if (element.matches("img, canvas, video, svg") && !element.parentElement.closest("svg")) {
      const box = reach(element, () => element.getBoundingClientRect());
      const from = element.currentSrc || element.querySelector("use")?.getAttribute("href") || "";
      const source = from.replace(location.origin, "").slice(0, 300);
      const tag = element.tagName.toLowerCase();
      if (box) add("image", element, `${tag} ${source}`, `${tag} ${source.slice(0, 60)}`, box);
    }
  }
  const mains = [...document.querySelectorAll("main, [role=main]")].filter((e) => e.checkVisibility());
  scrollTo({ top: 0, behavior: "instant" });
  return { items, mains: mains.length };
};
