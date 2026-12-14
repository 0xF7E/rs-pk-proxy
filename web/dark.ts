import type { Card } from "./render";
import { drawMoves, type Move, type Measurements } from "./moves";

type Modifier = { type: string; value: string };
export type Dark = {
  rarity: string;
  stage: "Stage 1" | "Stage 2";
  types: string[];
  hp: number;
  artist: string;
  evolvesFrom: string;
  moves: Move[];
  italic: string[];
  weaknesses: Modifier[];
  resistances: Modifier[];
  retreat: number;
  year: string;
  total: number;
  measured: Measurements | null;
};
type Bounds = Record<string, [number, number]>;
type Images = Map<string, HTMLImageElement>;
const faces = [
  "FuturaBT-BookItalic",
  "FrutigerLTStd-Black",
  "Futura-Bold",
  "GillSans",
  "GillSans-Italic",
  "GillSans-Bold",
  "GillSans-BoldItalic",
  "GillSans-CondensedBold",
  "FuturaBT-Heavy",
  "FuturaBT-Medium",
  "FuturaBT-MediumItalic",
];
let shared: Promise<Bounds> | undefined;
export function resources() {
  return (shared ??= Promise.all([
    fetch("dark/layers.json").then((r) => r.json() as Promise<Bounds>),
    ...faces.map(async (name) => {
      const face = await new FontFace(
        name,
        "url(fonts/" +
          name +
          (name === "FrutigerLTStd-Black" ? ".otf)" : ".ttf)"),
      ).load();
      document.fonts.add(face);
    }),
  ])
    .then(([bounds]) => bounds)
    .catch((error) => {
      shared = undefined;
      throw error;
    }));
}

export type Graphic = (
  name: string,
  x: number,
  y: number,
  width: number,
  height?: number,
) => void;

export async function compose(card: Card, d: Dark, canvas: HTMLCanvasElement) {
  const [first, second] = d.types;
  const color = first === "Darkness" ? second : first;
  const stage = d.stage === "Stage 1" ? 1 : 2;
  const modes: Record<string, GlobalCompositeOperation> = {
    panelDots: "soft-light",
    ["multiply" + stage]: "multiply",
    ["soft" + stage]: "soft-light",
    ["add" + stage]: "lighter",
  };
  const background = ["base", ...(second ? ["fade-" + color] : [])];
  const layers = [
    "panelDots",
    "panel",
    "border",
    second ? "orb-" + color : "single",
    ...["stage", "normal", "burn", "multiply", "soft", "add"].map(
      (name) => name + stage,
    ),
    "trim",
    ...(second ? ["dual", "Second-" + second, "First-" + first] : []),
  ];
  const portrait = card.id + "-portrait";
  const symbols = new Set([
    portrait,
    "set",
    "Colorless",
    ...[...d.weaknesses, ...d.resistances].map((m) => m.type),
  ]);
  for (const move of d.moves) {
    if (move.type) symbols.add(move.type);
    for (const cost of move.cost ?? []) symbols.add(cost);
    for (const match of move.text.matchAll(/\{(\w+)\}/g)) symbols.add(match[1]);
  }
  const images: Images = new Map();
  const [bounds] = await Promise.all([
    resources(),
    ...background.concat(layers, [...symbols]).map(async (name) => {
      const img = new Image();
      img.src = "dark/" + name + ".webp";
      await img.decode();
      images.set(name, img);
    }),
  ]);
  const ctx = canvas.getContext("2d")!;
  // The illustration has already been drawn. Insert textures behind it.
  for (const key of background.reverse()) {
    ctx.globalCompositeOperation = "destination-over";
    ctx.drawImage(images.get(key)!, ...bounds[key]);
  }
  ctx.globalCompositeOperation = "source-over";
  for (const key of layers) {
    ctx.globalCompositeOperation = modes[key] ?? "source-over";
    if (key === "burn" + stage) {
      // Canvas has Color Burn but lacks Photoshop's Linear Burn.
      linearBurn(ctx, images.get(key)!, bounds[key]);
      continue;
    }
    if (key === "single" && d.measured?.typeBounds) {
      const [x, y, w, h] = d.measured.typeBounds;
      const [sx, sy, tx, ty] = d.measured.registration;
      const size = Math.sqrt((w - x) * sx * (h - y) * sy);
      ctx.drawImage(
        images.get(key)!,
        ((((x + w) * sx) / 2 + tx - size / 2) * 1488) / 747,
        ((((y + h) * sy) / 2 + ty - size / 2) * 2079) / 1038,
        (size * 1488) / 747,
        (size * 2079) / 1038,
      );
    } else ctx.drawImage(images.get(key)!, ...bounds[key]);
  }
  ctx.save();
  ctx.scale(1488 / 747, 2079 / 1038);
  const graphic: Graphic = (key, x, y, w, h = w) => {
    const img = images.get(key)!;
    const scale = Math.min(w / img.width, h / img.height);
    const width = img.width * scale,
      height = img.height * scale;
    ctx.drawImage(img, x - width / 2, y - height / 2, width, height);
  };
  ctx.save();
  ctx.beginPath();
  ctx.arc(86, 506, 39, 0, Math.PI * 2);
  ctx.clip();
  graphic(portrait, 86, 506, 78);
  ctx.restore();

  const white = "#f7f7f2";
  function text(
    value: string,
    font: string,
    size: number,
    x: number,
    y: number,
    scale: number,
    align: CanvasTextAlign = "left",
    max = 700,
    ink = white,
  ) {
    ctx.save();
    ctx.font = size + "px " + font;
    ctx.textAlign = align;
    ctx.fillStyle = ink;
    const width = Math.min(max, ctx.measureText(value).width * scale);
    ctx.translate(x, y);
    ctx.scale(scale, 1);
    ctx.fillText(value, 0, 0, max / scale);
    ctx.restore();
    return width;
  }
  const hp = text(d.hp + " HP", "FuturaBT-Heavy", 42, 639, 86, 0.928, "right");
  text(
    card.name,
    "GillSans-CondensedBold",
    48.33,
    58,
    87,
    0.997,
    "left",
    639 - hp - 78,
  );
  if (second) {
    text("Evolves from", "GillSans-BoldItalic", 17, 299, 522.5, 0.85, "center");
    text(
      d.evolvesFrom,
      "GillSans-BoldItalic",
      17,
      327.5,
      537.7,
      0.85,
      "right",
      100,
    );
  } else
    text(
      "Evolves from " + d.evolvesFrom,
      "GillSans-BoldItalic",
      17,
      246.2,
      523.3,
      0.85,
    );
  text(
    "Illus. " + d.artist,
    "FuturaBT-MediumItalic",
    17,
    674,
    499,
    1.02,
    "right",
    305,
    "#192022",
  );
  drawMoves(ctx, d, graphic);
  function footer(label: string, x: number, types: string[]) {
    text(label, "GillSans-Bold", 17, x, 937, 0.9, "center");
    types.forEach((type, i) =>
      graphic(type, x + 43 * (i - (types.length - 1) / 2), 960, 38),
    );
  }
  for (const [label, x, mods] of [
    ["weakness", 150, d.weaknesses],
    ["resistance", 354, d.resistances],
  ] as const) {
    const value = [...new Set(mods.map((m) => m.value))].join("/");
    footer(
      label + (value && value !== "×2" ? " " + value : ""),
      x,
      mods.map((m) => m.type),
    );
  }
  footer("retreat cost", 559, Array(d.retreat).fill("Colorless"));
  text(
    "©" + d.year + " Pokémon/Nintendo",
    "FuturaBT-Medium",
    16,
    373,
    999,
    1,
    "center",
  );
  text(
    card.number + "/" + d.total,
    "FuturaBT-MediumItalic",
    17,
    655,
    999,
    1.02,
    "right",
  );
  graphic("set", 693, 987, 30);
  ctx.fillStyle = white;
  ctx.beginPath();
  if (d.rarity === "Uncommon") {
    ctx.moveTo(666, 987.5);
    ctx.lineTo(671.5, 993);
    ctx.lineTo(666, 998.5);
    ctx.lineTo(660.5, 993);
  } else
    for (let i = 0; i < 10; i++) {
      const r = i % 2 ? 2.3 : 5.5;
      ctx.lineTo(
        666 + r * Math.sin((i * Math.PI) / 5),
        993 - r * Math.cos((i * Math.PI) / 5),
      );
    }
  ctx.fill();
  ctx.restore();
}

export function linearBurn(
  ctx: CanvasRenderingContext2D,
  layer: HTMLImageElement,
  offset: [number, number],
) {
  const [x, y] = offset;

  const tmp = document.createElement("canvas");
  tmp.width = layer.width;
  tmp.height = layer.height;
  const mask = tmp.getContext("2d")!;
  mask.drawImage(layer, 0, 0);
  const src = mask.getImageData(0, 0, tmp.width, tmp.height).data;
  const dest = ctx.getImageData(x, y, tmp.width, tmp.height);
  for (let i = 0; i < src.length; i += 4) {
    for (let c = i; c < i + 3; c++)
      dest.data[c] -= (Math.min(dest.data[c], 255 - src[c]) * src[i + 3]) / 255;
  }
  ctx.putImageData(dest, x, y);
}
