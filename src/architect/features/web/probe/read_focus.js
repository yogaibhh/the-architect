// Where the last press of the Tab key went, or null at the end of the page.
(seen) => {
  const element = focusedElement();
  if (!element || seen.has(element)) return null;
  seen.add(element);
  element.scrollIntoView({ block: "center", inline: "nearest", behavior: "instant" });
  let box = element.getBoundingClientRect();
  // Styled checkboxes hide the real one and draw the focus on their label.
  if (box.width < 8 || box.height < 8) {
    box = (element.labels?.[0] ?? element.parentElement).getBoundingClientRect();
  }
  const ROOM = 12;
  const left = Math.max(0, Math.floor(box.left - ROOM)), top = Math.max(0, Math.floor(box.top - ROOM));
  const right = Math.min(innerWidth, Math.ceil(box.right + ROOM));
  const bottom = Math.min(innerHeight, Math.ceil(box.bottom + ROOM));
  const isOnScreen = right - left >= 1 && bottom - top >= 1;
  return {
    key: describeControl(element).key.slice(0, 200),
    label: callIt(element),
    clip: isOnScreen ? { x: left, y: top, width: right - left, height: bottom - top } : null,
    edge: Math.max(1, 2 * (box.width + box.height)),
  };
};
