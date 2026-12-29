// Compares two pictures of the same place, with and without keyboard focus.
// The answer is how many pixels changed for each pixel of the edge, so 1 is a line of one pixel.
async (stops) => {
  const found = [];
  for (const { focused, resting, edge } of stops) {
    const [one, other] = [await openPicture(focused), await openPicture(resting)];
    const read = ({ context, width, height }) => context.getImageData(0, 0, width, height).data;
    const [a, b] = [read(one), read(other)];
    let clear = 0, faint = 0;
    for (let i = 0; i < a.length; i += 4) {
      if (a[i] === b[i] && a[i + 1] === b[i + 1] && a[i + 2] === b[i + 2]) continue;
      const change = contrast([a[i], a[i + 1], a[i + 2]], [b[i], b[i + 1], b[i + 2]]);
      if (change >= 3) clear += 1;
      if (change >= 1.2) faint += 1;
    }
    found.push({ clear: clear / edge, faint: faint / edge });
  }
  return found;
};
