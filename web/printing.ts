import type { Card } from "./render";
import { cover, illustration } from "./scans";
import { linearBurn, resources } from "./dark";
import {
  body,
  label,
  title,
  type Box,
  type Line,
  type Label,
  type Style,
} from "./typography";

type Plan = {
  kind: "pokemon" | "trainer" | "energy";
  background: string;
  layers: string[];
  rect: Box;
  graphics: [string, ...Box][];
  labels: Label[];
  lines: Line[];
  ink: string;
  name: string;
  hp?: number;
  hpWhite?: boolean;
  owner?: string;
  star?: boolean;
  orb?: Box;
  dots?: number;
  titleStyle: Style;
  hpStyle: Style;
  subStyle: Style;
  subtype?: string;
  titleInk?: Box;
  hpInk?: Box;
  suffix?: number;
  spill?: [string, ...Box];
  band?: string;
  gradient?: string[];
  tint: string;
  stroke: string;
  visible: number;
};
type Positions = Record<string, [number, number]>;
type Context = CanvasRenderingContext2D;
const sx = 1488 / 747,
  sy = 2079 / 1038;
let positions: Promise<Positions> | undefined;

async function json<T>(url: string): Promise<T> {
  const response = await fetch(url);
  if (!response.ok) throw Error("Missing " + url);
  return response.json();
}
async function load(src: string) {
  const img = new Image();
  img.src = src;
  await img.decode();
  return img;
}

function art(
  ctx: Context,
  p: Plan,
  img: HTMLImageElement | HTMLCanvasElement,
  custom: boolean,
) {
  const [x, y, w, height] = p.rect;
  const h = p.kind === "energy" ? Math.round((p.visible - 107) * sy) : height;
  if (p.spill && !custom) {
    // The masked overhang was registered to the entire illustration.
    ctx.drawImage(img, x, y, w, h);
    return;
  }
  if (custom) {
    ctx.fillStyle = "white";
    ctx.fillRect(x, y, w, h);
  }
  cover(ctx, img, x, y, w, h);
  if (h < height) {
    // Extend the last strip behind the translucent Special Energy panel.
    ctx.save();
    ctx.beginPath();
    ctx.rect(x, y + h, w, height - h);
    ctx.clip();
    ctx.filter = "blur(36px)";
    ctx.drawImage(
      ctx.canvas,
      x,
      y + h - 16,
      w,
      16,
      x - 100,
      y + h - 100,
      w + 200,
      height - h + 200,
    );
    ctx.restore();
  }
}
function energyFill(ctx: Context, p: Plan) {
  if (!p.band && !p.gradient) return;
  ctx.save();
  ctx.scale(sx, sy);
  const y = p.band ? 950 : 711;
  const gradient = ctx.createLinearGradient(0, y, 0, 1009);
  if (p.band) {
    gradient.addColorStop(0, p.band + "00");
    gradient.addColorStop(10 / 59, p.band);
    gradient.addColorStop(1, p.band);
  } else if (p.gradient) {
    p.gradient.forEach((value, i) =>
      gradient.addColorStop([0, 0.25, 1][i], value),
    );
  }
  ctx.fillStyle = gradient;
  ctx.fillRect(30, y, 687, 1009 - y);
  ctx.restore();
}

function header(ctx: Context, p: Plan) {
  if (p.kind === "energy") {
    ctx.save();
    ctx.font = "60px FrutigerLTStd-Black";
    const m = ctx.measureText("ENERGY");
    ctx.translate(55, 43);
    ctx.scale(
      270 / (m.actualBoundingBoxLeft + m.actualBoundingBoxRight),
      44 / (m.actualBoundingBoxAscent + m.actualBoundingBoxDescent),
    );
    ctx.fillStyle = p.tint;
    ctx.strokeStyle = p.stroke;
    ctx.lineWidth = 1.1;
    ctx.strokeText(
      "ENERGY",
      m.actualBoundingBoxLeft,
      m.actualBoundingBoxAscent,
    );
    ctx.fillText("ENERGY", m.actualBoundingBoxLeft, m.actualBoundingBoxAscent);
    ctx.restore();
    return 0;
  }
  if (p.kind === "trainer") {
    let right = 667;
    if (p.hp) {
      const hp = title(
        ctx,
        "HP " + p.hp,
        "FuturaBT-Heavy",
        p.hpStyle,
        37.5,
        666,
        143,
        true,
        150,
        p.ink,
        p.hpInk,
      );
      right = hp.left - (p.hpStyle.gap ?? 19);
    }
    title(
      ctx,
      p.name,
      "GillSans-CondensedBold",
      p.titleStyle,
      45,
      right,
      143,
      true,
      right - 80,
      p.ink,
      p.titleInk,
    );
    if (p.subtype)
      title(
        ctx,
        p.subtype,
        "FuturaBT-BookItalic",
        p.subStyle,
        25,
        691,
        83.2,
        true,
        330,
        p.ink,
      );
    return 0;
  }
  const color = p.star ? "#354e40" : "#000";
  const hp = title(
    ctx,
    p.hp + " HP",
    "FuturaBT-Heavy",
    p.hpStyle,
    37.5,
    634,
    82,
    true,
    150,
    p.hpWhite ? "#f7f7f2" : color,
    p.hpInk,
  );
  let x = 60;
  let value = p.name;
  if (p.owner) {
    const prefix = p.owner;
    x =
      title(
        ctx,
        prefix.toUpperCase(),
        "GillSans-CondensedBold",
        p.titleStyle,
        22.55,
        x,
        85,
        false,
        prefix.includes(" ") ? 164 : 108,
        color,
      ).right + 7 - p.titleStyle.offset[0];
    value = value.slice(prefix.length + 1);
  }
  const suffix = p.suffix === undefined ? 0 : p.star ? 76 : 60;
  const limit = p.layers.some((key) => key.startsWith("delta-stage"))
    ? 327
    : hp.left - 20;
  return title(
    ctx,
    value,
    "GillSans-CondensedBold",
    p.titleStyle,
    50,
    x,
    85,
    false,
    limit - x - suffix,
    color,
    p.titleInk,
  ).right;
}

export async function printing(card: Card, custom?: File) {
  const [p, offsets, dark, source] = await Promise.all([
    json<Plan>("library/" + card.plan + ".json"),
    (positions ??= json<Positions>("layers/index.json").catch((e) => {
      positions = undefined;
      throw e;
    })),
    resources(),
    illustration(card, custom),
  ]);
  const images = new Map<string, HTMLImageElement>();
  const files = new Map<string, string>();
  const keys = [p.background, ...p.layers];
  const strip = "wash-" + p.background.replace(/^texture-/, "");
  const wash = offsets[strip] && p.layers.some((key) => key === "stage0" || key === "delta-stage0")
    ? strip
    : undefined;
  if (wash) files.set(wash, "layers/" + wash + ".webp");
  if (p.dots) {
    const i = keys.findIndex((k) => /stage\d$/.test(k));
    keys.splice(
      i + 1,
      0,
      ...["normal", "burn", "multiply", "soft", "add"].map(
        (mode) => "dark/" + mode + p.dots,
      ),
    );
  }
  for (const key of keys)
    files.set(key, (key.startsWith("dark/") ? "" : "layers/") + key + ".webp");
  for (const [key] of p.graphics) files.set(key, "library/" + key + ".webp");
  if (p.spill && !custom)
    files.set(p.spill[0], "library/" + p.spill[0] + ".webp");
  for (const line of p.lines) {
    for (const token of line.text.matchAll(/\{(\w+)\}/g)) {
      const name = token[1];
      files.set(
        "inline/" + name,
        name === "Star" ? "layers/star.webp" : "dark/" + name + ".webp",
      );
    }
  }
  await Promise.all(
    [...files].map(async ([key, path]) => images.set(key, await load(path))),
  );
  const canvas = document.createElement("canvas");
  canvas.width = 1488;
  canvas.height = 2079;
  const ctx = canvas.getContext("2d")!;
  ctx.imageSmoothingQuality = "high";
  ctx.drawImage(images.get(p.background)!, ...offsets[p.background]);
  if (wash) ctx.drawImage(images.get(wash)!, ...offsets[wash]);
  art(ctx, p, source.art, !!custom);
  if (p.kind === "energy") energyFill(ctx, p);
  for (const key of keys.slice(1)) {
    const layer = images.get(key)!;
    const offset = key.startsWith("dark/") ? dark[key.slice(5)] : offsets[key];
    if (key.startsWith("dark/burn")) {
      linearBurn(ctx, layer, offset);
      continue;
    }
    ctx.globalCompositeOperation = key.startsWith("dark/soft")
      ? "soft-light"
      : key.startsWith("dark/add")
        ? "lighter"
        : key.startsWith("dark/multiply")
          ? "multiply"
          : "source-over";
    if (key.startsWith("type-") && p.orb) {
      const [l, t, r, b] = p.orb;
      const size = Math.sqrt((r - l) * (b - t));
      ctx.drawImage(
        layer,
        ((l + r - size) * sx) / 2,
        ((t + b - size) * sy) / 2,
        size * sx,
        size * sy,
      );
    } else ctx.drawImage(layer, ...offset);
  }
  ctx.globalCompositeOperation = "source-over";
  ctx.scale(sx, sy);
  if (p.spill && !custom) {
    const [key, ...rect] = p.spill;
    // Map the mask back through the same transform as the Star art window.
    const mask = images.get(key)!;
    const [, , left, top] = card.crop!;
    const [x, y, w, h] = p.rect;
    const dx = Math.round(((rect[0] * sx - x) * source.art.width) / w);
    const dy = Math.round(((rect[1] * sy - y) * source.art.height) / h);
    const spill = document.createElement("canvas");
    spill.width = mask.width;
    spill.height = mask.height;
    const fg = spill.getContext("2d")!;
    fg.drawImage(mask, 0, 0);
    fg.globalCompositeOperation = "source-in";
    fg.drawImage(source.scan!, -left - dx, -top - dy);
    ctx.drawImage(spill, ...rect);
  }
  const edge = header(ctx, p);
  for (const [i, [key, x, y, w, h]] of p.graphics.entries()) {
    const img = images.get(key)!;
    const scale = Math.min(w / img.width, h / img.height);
    const width = img.width * scale,
      height = img.height * scale;
    ctx.drawImage(
      img,
      x + (i === p.suffix ? edge : 0) - width / 2,
      y - height / 2,
      width,
      height,
    );
  }
  body(ctx, p.lines, p.ink, images);
  for (const item of p.labels) label(ctx, item);
  return canvas;
}
