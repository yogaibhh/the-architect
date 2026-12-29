// Shared by the other probes: every probe runs inside a function that starts with these lines.
const squeeze = (text) => (text ?? "").replace(/\s+/g, " ").trim();
// A control has the same key before and after a patch, unless its text, target or state changed.
const describeControl = (element) => {
  const inner = [...element.querySelectorAll("img[alt]")].map((image) => image.alt).join(" ");
  const name = squeeze(element.innerText) || squeeze(inner);
  const target = element.getAttribute("href") ?? element.getAttribute("type") ?? "";
  const state = element.disabled || element.ariaDisabled === "true" ? " (disabled)" : "";
  const tag = element.tagName.toLowerCase();
  return { key: `${tag} ${name} ${target}${state}`, label: name || `${tag} ${target}` };
};
// Fields have no text of their own, so a message about them uses their label.
const callIt = (element) => {
  const field = squeeze(element.labels?.[0]?.innerText || element.ariaLabel);
  return (field || describeControl(element).label).trim().slice(0, 80);
};
const focusedElement = () => {
  let element = document.activeElement;
  while (element?.shadowRoot?.activeElement) element = element.shadowRoot.activeElement;
  const isPage = !element || element === document.body || element === document.documentElement;
  return isPage ? null : element;
};
const light = ([r, g, b]) => {
  const [x, y, z] = [r, g, b].map((v) => {
    const c = v / 255;
    return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * x + 0.7152 * y + 0.0722 * z;
};
const contrast = (one, other) => {
  const [a, b] = [light(one), light(other)];
  return (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05);
};
const openPicture = async (picture) => {
  const blob = await (await fetch(`data:image/png;base64,${picture}`)).blob();
  const image = await createImageBitmap(blob);
  const canvas = new OffscreenCanvas(image.width, image.height);
  const context = canvas.getContext("2d", { willReadFrequently: true });
  context.drawImage(image, 0, 0);
  return { width: image.width, height: image.height, context };
};
