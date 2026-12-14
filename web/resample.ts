// Match the desktop Lanczos crop at fractional scan coordinates. A browser's
// default bilinear enlargement softens the small foil highlights and linework.
function weights(start: number, end: number, count: number, limit: number) {
  function sinc(x: number) {
    return x === 0 ? 1 : Math.sin(Math.PI * x) / (Math.PI * x);
  }
  return Array.from({ length: count }, (_, i) => {
    const center = start + ((i + 0.5) * (end - start)) / count - 0.5;
    const first = Math.max(0, Math.floor(center) - 2);
    const last = Math.min(limit, Math.floor(center) + 4);
    const taps = [];
    let sum = 0;
    for (let j = first; j < last; j++) {
      const d = j - center;
      const weight = sinc(d) * sinc(d / 3);
      sum += weight;
      taps.push(weight);
    }
    return { first, taps: taps.map((w) => w / sum) };
  });
}

export function enlargeCrop(
  scan: HTMLImageElement,
  target: CanvasRenderingContext2D,
  left: number,
  top: number,
  right: number,
  bottom: number,
) {
  const { width, height } = target.canvas;
  const source = document.createElement("canvas");
  source.width = scan.width;
  source.height = scan.height;
  const context = source.getContext("2d")!;
  context.drawImage(scan, 0, 0);
  const input = context.getImageData(0, 0, scan.width, scan.height).data;
  const output = target.createImageData(width, height);
  const horizontal = weights(left, right, width, scan.width);
  const vertical = weights(top, bottom, height, scan.height);
  const firstRow = vertical[0].first;
  const last = vertical[height - 1];
  const stride = width * 4;
  const rows = new Uint8ClampedArray(
    (last.first + last.taps.length - firstRow) * stride,
  );
  for (let y = firstRow; y < last.first + last.taps.length; y++) {
    for (let x = 0; x < width; x++) {
      const { first, taps } = horizontal[x];
      for (let c = 0; c < 3; c++) {
        const offset = (y * scan.width + first) * 4 + c;
        let value = 0;
        for (let k = 0; k < taps.length; k++)
          value += input[offset + k * 4] * taps[k];
        rows[(y - firstRow) * stride + x * 4 + c] = value;
      }
    }
  }
  for (let y = 0; y < height; y++) {
    const { first, taps } = vertical[y];
    for (let x = 0; x < stride; x++) {
      let value = 0;
      for (let k = 0; k < taps.length; k++)
        value += rows[(first - firstRow + k) * stride + x] * taps[k];
      output.data[y * stride + x] = x % 4 === 3 ? 255 : value;
    }
  }
  target.putImageData(output, 0, 0);
}
