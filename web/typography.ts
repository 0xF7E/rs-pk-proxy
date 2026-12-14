export type Box = [number, number, number, number];
type Context = CanvasRenderingContext2D;
export type Label = {
  text: string;
  name: string;
  font: string;
  fontStyle: string;
  size: number;
  x: number;
  y: number;
  horizontalScale: number;
  align: CanvasTextAlign;
  color: string;
  italic: boolean;
  weight: number;
};
export type Line = {
  label: string;
  text: string;
  box: Box;
  color: string | null;
  paragraph: string | null;
  italic: [number, number][];
  font: string;
  style: string;
  baseline: boolean;
  natural: boolean;
};
export type Style = {
  size: number;
  horizontalScale: number;
  offset: [number, number];
  edge?: number;
  wordSpace?: number;
  gap?: number;
};

const condensed = "GillSans-CondensedBold";
function face(family: string, bold: boolean, italic: boolean) {
  if (family === "Gill Sans Condensed") return condensed;
  if (family === "Futura-Bold") return family;
  if (family === "Futura Md BT")
    return italic ? "FuturaBT-MediumItalic" : "FuturaBT-Medium";
  return (
    "GillSans" +
    (bold || italic ? "-" : "") +
    (bold ? "Bold" : "") +
    (italic ? "Italic" : "")
  );
}

export function label(ctx: Context, l: Label) {
  ctx.save();
  ctx.translate(l.x, l.y);
  ctx.scale(l.horizontalScale / 100, 1);
  ctx.font = l.size + "px " + face(l.font, l.weight === 700, l.italic);
  ctx.textAlign = l.align;
  ctx.fillStyle = l.color;
  ctx.fillText(l.text, 0, 0);
  ctx.restore();
}

// Work in font ems. The same metrics drive wrapping, horizontal fitting and ink placement.
function measure(ctx: Context, text: string, font: string) {
  ctx.font = "200px " + font;
  const m = ctx.measureText(text);
  return {
    advance: m.width / 200,
    left: -m.actualBoundingBoxLeft / 200,
    right: m.actualBoundingBoxRight / 200,
    top: m.actualBoundingBoxAscent / 200,
    bottom: m.actualBoundingBoxDescent / 200,
  };
}

export function title(
  ctx: Context,
  value: string,
  font: string,
  style: Style,
  nominal: number,
  x: number,
  y: number,
  right: boolean,
  limit: number,
  color: string,
  target?: Box,
) {
  const m = measure(ctx, value, font);
  const size = nominal * style.size;
  const ink = m.right - m.left;
  const width = Math.min(
    limit,
    target
      ? target[2] - target[0]
      : ink * size * style.horizontalScale +
          (style.wordSpace ?? 0) * (value.split(" ").length - 1),
  );
  const edge = style.edge ?? x + style.offset[0];
  const left = right ? edge - width : edge;
  const base = target
    ? (target[1] + target[3] + (m.top - m.bottom) * size) / 2
    : y + style.offset[1];
  ctx.save();
  ctx.translate(left, base);
  ctx.scale(width / (ink * size), 1);
  ctx.font = size + "px " + font;
  ctx.fillStyle = color;
  ctx.fillText(value, -m.left * size, 0);
  ctx.restore();
  return { left, right: left + width };
}

function layout(ctx: Context, line: Line) {
  // Symbol tokens occupy a single em and one character in the italic span indices.
  let index = 0,
    advance = 0,
    top = 0,
    bottom = 0,
    spaces = 0;
  const runs = Array.from(
    line.text.matchAll(/\{(\w+)\}|\s|[^\s{]+/gu),
    (match) => {
      const text = match[0],
        symbol = match[1];
      const italic =
        line.style === "italic" ||
        line.italic.some(([a, b]) => index >= a && index < b);
      const font = face(line.font, line.style === "bold", italic);
      const m = measure(ctx, text, font);
      const start = advance;
      if (!symbol) {
        top = Math.max(top, m.top);
        bottom = Math.max(bottom, m.bottom);
      }
      if (text === " ") spaces++;
      advance += symbol ? 1 : m.advance;
      index += symbol ? 1 : text.length;
      return { text, font, symbol, start, m };
    },
  );
  const first = runs.find((r) => r.text.trim());
  const last = [...runs].reverse().find((r) => r.text.trim());
  const left = first && !first.symbol ? first.start + first.m.left : 0;
  const right = last && !last.symbol ? last.start + last.m.right : advance;
  const [x, y, r, b] = line.box;
  // The ink of an isolated + sits entirely above the font baseline.
  // Keep the signed descent so we fit its strokes, excluding blank space.
  if (line.label.endsWith(" damage modifier")) bottom = runs[0].m.bottom;
  const height = top + (line.baseline ? 0 : bottom) || 1;
  const ink = right - left;
  if (!(ink > 0)) throw Error("Empty text bounds: " + line.label);
  return {
    runs,
    left,
    spaces,
    top,
    bottom,
    ink,
    size: (b - y) / height,
    width: r - x,
    line,
  };
}

export function body(
  ctx: Context,
  lines: Line[],
  ink: string,
  images: Map<string, HTMLImageElement>,
) {
  const groups = new Map<string, ReturnType<typeof layout>[]>();
  for (const l of lines) {
    const key = l.paragraph ?? l.label;
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key)!.push(layout(ctx, l));
  }
  for (const group of groups.values()) {
    const sizes = group.map((row) => row.size).sort((a, b) => a - b);
    const size =
      (sizes[Math.floor((sizes.length - 1) / 2)] +
        sizes[Math.floor(sizes.length / 2)]) /
      2;
    const unit = Math.min(...group.map((row) => row.width / row.ink));
    for (const row of group) {
      const { line, spaces, runs } = row;
      const [x, y, , b] = line.box;
      const base =
        (y + b + (row.top - (line.baseline ? 0 : row.bottom)) * size) / 2;
      const extra =
        spaces && !line.natural ? (row.width - unit * row.ink) / spaces : 0;
      let shift = 0;
      ctx.fillStyle = line.color ?? ink;
      for (const run of runs) {
        const left = x + (run.start - row.left) * unit + shift;
        if (run.symbol) {
          const d = Math.min(unit, 1.2 * (b - y));
          ctx.drawImage(
            images.get("inline/" + run.symbol)!,
            left + (unit - d) / 2,
            (y + b - d) / 2,
            d,
            d,
          );
        } else if (run.text === " ") shift += extra;
        else {
          ctx.save();
          ctx.translate(left, base);
          // Draw small damage marks at the measured em. Font hinting at the
          // final size otherwise shifts their ink away from the digit baseline.
          const em = line.label.endsWith(" damage modifier") ? 200 : size;
          ctx.scale(unit / em, size / em);
          ctx.font = em + "px " + run.font;
          ctx.fillText(run.text, 0, 0);
          ctx.restore();
        }
      }
    }
  }
}
