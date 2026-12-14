import { cover, illustration, type Crop } from "./scans";
import { printing } from "./printing";
import { compose, type Dark } from "./dark";
import type { Facts } from "./query";
export type Card = {
  facts: Facts;
  dark?: Dark;
  plan?: string;
  thumb?: string;
  crop?: Crop;
  lanczos?: boolean;
  warp?: [number, number];
  scan?: string;
  unsupported?: boolean;
  id: string;
  name: string;
  code: string;
  number: string;
  set: string;
  x: number;
  y: number;
};

export async function render(card: Card, custom?: File) {
  if (card.unsupported) throw Error("Unsupported printing");
  if (card.plan) return printing(card, custom);
  if (!card.dark) throw Error("Missing browser layout");
  const { art } = await illustration(card, custom);
  const canvas = document.createElement("canvas");
  canvas.width = 1488;
  canvas.height = 2079;
  const ctx = canvas.getContext("2d")!;
  ctx.imageSmoothingQuality = "high";
  if (custom) {
    ctx.fillStyle = "white";
    ctx.fillRect(card.x, card.y, 1257, 793);
  }
  cover(ctx, art, card.x, card.y, 1257, 793);
  await compose(card, card.dark, canvas);
  return canvas;
}

// Canvas encoders default to screen density. Replace any existing pHYs
// with one 600 dpi chunk immediately after IHDR, retaining all other chunks.
export async function png(canvas: HTMLCanvasElement) {
  const blob = await new Promise<Blob>((resolve, reject) =>
    canvas.toBlob((b) =>
      b ? resolve(b) : reject(Error("PNG encoding failed")),
    ),
  );
  const bytes = new Uint8Array(await blob.arrayBuffer());
  const view = new DataView(bytes.buffer);
  const chunk = new Uint8Array(21);
  const data = new DataView(chunk.buffer);
  data.setUint32(0, 9);
  chunk.set(new TextEncoder().encode("pHYs"), 4);
  data.setUint32(8, 23622);
  data.setUint32(12, 23622);
  chunk[16] = 1;
  let crc = -1;
  for (const byte of chunk.subarray(4, 17)) {
    crc ^= byte;
    for (let i = 0; i < 8; i++) crc = (crc >>> 1) ^ (crc & 1 ? 0xedb88320 : 0);
  }
  data.setUint32(17, ~crc);
  const parts = [bytes.slice(0, 33), chunk];
  for (let i = 33; i < bytes.length; ) {
    const end = i + 12 + view.getUint32(i);
    if (view.getUint32(i + 4) !== 0x70485973)
      parts.push(bytes.subarray(i, end));
    i = end;
  }
  return new Uint8Array(await new Blob(parts).arrayBuffer());
}
