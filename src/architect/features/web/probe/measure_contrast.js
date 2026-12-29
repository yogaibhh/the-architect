// Compares the colour of each text with the pixels behind it, taken from a picture of the page
// without its text. This does not depend on the rules Lighthouse uses.
async ({ picture, texts }) => {
  const image = await openPicture(picture);
  return texts.map(({ color, lines }) => {
    const found = [];
    for (const [x, y, w, h] of lines) {
      // The middle of the line, where the letters are. The edges can lie outside the background.
      const top = Math.round(y + h * 0.25), height = Math.max(1, Math.round(h * 0.5));
      const left = Math.round(x), width = Math.max(1, Math.round(w));
      if (left < 0 || top < 0 || left + width > image.width || top + height > image.height) continue;
      const { data } = image.context.getImageData(left, top, width, height);
      for (let i = 0; i < data.length; i += 8) {
        const behind = [data[i], data[i + 1], data[i + 2]];
        const seen = behind.map((v, n) => color[n] * color[3] + v * (1 - color[3]));
        found.push(contrast(seen, behind));
      }
    }
    if (!found.length) return null;
    found.sort((a, b) => a - b);
    return found[Math.floor(found.length * 0.05)];
  });
};
