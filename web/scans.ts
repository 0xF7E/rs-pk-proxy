import { enlargeCrop } from "./resample";
import type { Card } from "./render";

type ImageSource = HTMLImageElement | HTMLCanvasElement;
export type Crop = [number, number, number, number, number, number];

const pending = new Map<string, Promise<HTMLImageElement>>();

async function decode(blob: Blob) {
  const url = URL.createObjectURL(blob);
  try {
    const img = new Image();
    img.src = url;
    await img.decode();
    return img;
  } finally {
    URL.revokeObjectURL(url);
  }
}

// Share simultaneous preview and ZIP requests. Let the browser's HTTP cache
// handle later reads without retaining hundreds of decoded scans in memory.
async function download(url: string) {
  const response = await fetch(url, {
    credentials: "omit",
    referrerPolicy: "no-referrer",
    signal: AbortSignal.timeout(20000),
  });
  if (!response.ok) throw new Error("Scan unavailable: " + response.status);
  return decode(await response.blob());
}

export async function illustration(card: Card, custom?: File) {
  if (custom) return { art: await decode(custom) };
  const url = card.scan;
  if (!url) throw new Error("Missing scan source for " + card.id);
  if (!pending.has(url)) {
    pending.set(
      url,
      download(url).finally(() => pending.delete(url)),
    );
  }
  const scan = await pending.get(url)!;
  if (!card.crop) {
    // Only the isolated Unown ? asset is already cropped.
    if (card.id === "ex10-?" && url.startsWith("library/"))
      return { art: scan };
    throw new Error("Missing crop for " + card.id);
  }
  const [width, height, x, y, right, bottom] = card.crop;
  if (scan.width !== width || scan.height !== height) {
    throw new Error("Scan size changed for " + card.id);
  }
  const art = document.createElement("canvas");
  art.width = card.warp?.[0] ?? Math.round(right - x);
  art.height = card.warp?.[1] ?? Math.round(bottom - y);
  const ctx = art.getContext("2d")!;
  ctx.imageSmoothingQuality = "high";
  if (card.lanczos) enlargeCrop(scan, ctx, x, y, right, bottom);
  else
    ctx.drawImage(
      scan,
      x,
      y,
      right - x,
      bottom - y,
      0,
      0,
      art.width,
      art.height,
    );
  return { art, scan };
}

// Fit an illustration without distorting its aspect ratio.
export function cover(
  ctx: CanvasRenderingContext2D,
  img: ImageSource,
  x: number,
  y: number,
  w: number,
  h: number,
) {
  const scale = Math.max(w / img.width, h / img.height);
  const sw = w / scale,
    sh = h / scale;
  ctx.drawImage(
    img,
    (img.width - sw) / 2,
    (img.height - sh) / 2,
    sw,
    sh,
    x,
    y,
    w,
    h,
  );
}
