import type { Dark, Graphic } from "./dark";
export type Move = {
  name: string;
  type?: string;
  cost?: string[];
  damage?: string;
  mark?: {
    symbol: string;
    reserve: number;
    inset: number;
    bold: boolean;
    width: number;
    height: number;
    lift: number;
  };
  text: string;
};
type Box = [number, number, number, number];
type Placement = {
  ink: Box;
  damage?: Box;
  badge?: Box;
  orbs?: Box;
  lines?: [number, ...Box][];
};
export type Measurements = {
  registration: Box;
  typeBounds?: Box;
  panelSeam: number;
  moves: Record<string, Placement>;
};
type Word = { text: string; face: string; symbol?: string; width: number };
const regular = "GillSans",
  condensed = "GillSans-CondensedBold";
const white = "#f7f7f2";
export function drawMoves(
  ctx: CanvasRenderingContext2D,
  d: Dark,
  graphic: Graphic,
) {
  // Measure at a large, stable em to avoid wrapping changes from small-size hinting.
  function metric(text: string, face: string) {
    ctx.font = "200px " + face;
    const m = ctx.measureText(text);
    return {
      width: m.width / 200,
      ascent: m.actualBoundingBoxAscent / 200,
      descent: m.actualBoundingBoxDescent / 200,
      left: m.actualBoundingBoxLeft / 200,
      ink: (m.actualBoundingBoxRight + m.actualBoundingBoxLeft) / 200,
    };
  }
  const space = metric(" ", regular).width;
  function words(text: string): Word[] {
    if (!text) return [];
    let pos = 0;
    return text.split(/\s+/).map((value) => {
      const face = d.italic.some((phrase) => {
        const i = text.indexOf(phrase);
        return i >= 0 && pos >= i && pos < i + phrase.length;
      })
        ? "GillSans-Italic"
        : regular;
      pos += value.length + 1;
      const token = value.match(/^\{(\w+)\}(.*)$/);
      const word = token ? token[2] : value;
      return {
        text: word,
        face,
        symbol: token?.[1],
        width: metric(word, face).width + (token ? 1 : 0),
      };
    });
  }
  const moves = d.moves.map((move) => ({
    move,
    words: words(move.text),
    name: metric(move.name, condensed),
  }));
  const width = (line: Word[]) =>
    line.reduce((n, w) => n + w.width, 0) + space * (line.length - 1);
  function wrap(tokens: Word[], size: number) {
    const lines: Word[][] = [];
    let line: Word[] = [];
    for (let i = 0; i < tokens.length; ) {
      const start = i++;
      while (i < tokens.length && (tokens[i].symbol || tokens[i - 1].symbol))
        i++;
      const group = tokens.slice(start, i);
      if (line.length && width([...line, ...group]) * size * 0.92 > 533.5) {
        lines.push(line);
        line = [];
      }
      line.push(...group);
    }
    if (line.length) lines.push(line);
    return lines;
  }
  function ink(value: string, face: string, [l, t, r, b]: Box, color: string) {
    const m = metric(value, face);
    const size = (b - t) / (m.ascent + m.descent);
    ctx.save();
    ctx.fillStyle = color;
    const em = /^[+×-]$/.test(value) ? 200 : size;
    ctx.font = em + "px " + face;
    ctx.translate(l, t + size * m.ascent);
    ctx.scale((r - l) / (m.ink * em), size / em);
    ctx.fillText(value, m.left * em, 0);
    ctx.restore();
  }
  function line(
    tokens: Word[],
    x: number,
    y: number,
    size: number,
    scale: number,
    target?: number,
  ) {
    const extra =
      target && tokens.length > 1
        ? (target - width(tokens) * size * scale) / (tokens.length - 1)
        : 0;
    ctx.fillStyle = white;
    for (const word of tokens) {
      if (word.symbol)
        graphic(
          word.symbol,
          x + (size * scale) / 2,
          y - size * 0.34,
          size * 0.89,
        );
      ctx.save();
      ctx.font = size + "px " + word.face;
      ctx.translate(x, y);
      ctx.scale(scale, 1);
      ctx.fillText(word.text, word.symbol ? size : 0, 0);
      ctx.restore();
      x += (word.width + space) * size * scale + extra;
    }
  }
  function heading(move: Move, layout: Placement) {
    ink(
      move.name,
      condensed,
      layout.ink,
      move.type === "Poké-Power" ? "#ec2429" : move.type ? "#298947" : white,
    );
    if (move.damage && layout.damage) {
      const [l, t, r, b] = layout.damage;
      const mark = move.mark;
      if (mark) {
        const h = b - t;
        const end = r - h * mark.reserve;
        const x = r - h * (mark.inset + mark.width);
        const y = b - h * mark.lift;
        ink(move.damage.slice(0, -1), regular, [l, t, end, b], white);
        ink(
          mark.symbol,
          mark.bold ? "GillSans-Bold" : regular,
          [x, y - h * mark.height, x + h * mark.width, y],
          white,
        );
      } else ink(move.damage, regular, layout.damage, white);
    }
    if (move.type && layout.badge) {
      const [l, t, r, b] = layout.badge;
      graphic(move.type, (l + r) / 2, (t + b) / 2, r - l, b - t);
    }
    if (layout.orbs) {
      const [x, y, pitch, diameter] = layout.orbs;
      move.cost?.forEach((cost, i) =>
        graphic(cost, x + i * pitch, y, diameter),
      );
    }
  }
  const measured = d.measured;
  if (measured) {
    const [sx, sy, tx, ty] = measured.registration;
    const box = ([l, t, r, b]: Box): Box => [
      l * sx + tx,
      t * sy + ty,
      r * sx + tx,
      b * sy + ty,
    ];
    for (const { move, words } of moves) {
      const m = measured.moves[move.name];
      heading(move, {
        ink: box(m.ink),
        damage: m.damage && box(m.damage),
        badge: m.badge && box(m.badge),
        orbs: m.orbs && [
          (measured.panelSeam -
            ((move.cost?.length ?? 0) > 1 ? m.orbs[2] : 0)) *
            sx +
            tx,
          m.orbs[1] * sy + ty,
          m.orbs[2] * sx,
          m.orbs[3] * sy,
        ],
      });
      let offset = 0;
      const lines = (m.lines ?? []).map(([count, l, t, r, b]) => {
        const tokens = words.slice(offset, offset + count);
        offset += count;
        const metrics = metric(tokens.map((w) => w.text).join(" "), regular);
        return {
          tokens,
          metrics,
          x: l * sx + tx,
          y: t * sy + ty,
          w: (r - l) * sx,
          size: ((b - t) * sy) / (metrics.ascent + metrics.descent),
        };
      });
      if (offset !== words.length)
        throw Error("Measured line breaks do not match " + move.name);
      if (!lines.length) continue;
      const sizes = lines.map((l) => l.size).sort((a, b) => a - b);
      const size = sizes[Math.floor(sizes.length / 2)];
      const scale = Math.min(...lines.map((l) => l.w / width(l.tokens) / size));
      for (const l of lines)
        line(l.tokens, l.x, l.y + l.metrics.ascent * size, size, scale, l.w);
    }
    return;
  }
  // Same guide geometry as proxy_layout.pokemon_profile, in 747 × 1038 units.
  const [top, bottom] = d.types.length === 2 ? [568, 896] : [535, 860];
  for (let size = 32; size >= 16; size -= 0.5) {
    const plans = moves.map(({ move, words, name }) => {
      const lines = wrap(words, size);
      const headingSize = move.type ? 38.3 : 45;
      const ascent = name.ascent * headingSize;
      const gap = move.type ? 21.7 : 13;
      const first = lines.length
        ? metric(lines[0].map((w) => w.text).join(" "), regular).ascent * size
        : 0;
      const height =
        ascent +
        (lines.length ? gap + first + (lines.length - 1) * (size + 1) : 0);
      return { move, name, lines, ascent, headingSize, first, gap, height };
    });
    const free = bottom - top - plans.reduce((sum, p) => sum + p.height, 0);
    const gaps = plans.length - 1;
    if (free < 27 * gaps) continue;
    const gap = gaps ? Math.min(63, free / gaps) : 0;
    let y = top + (free - gap * gaps) / 2;
    for (const p of plans) {
      const { move, name, headingSize } = p;
      const baseline = y + p.ascent;
      const count = move.cost?.length ?? 0;
      const left = move.type ? 316 : count < 4 ? 192 : count === 4 ? 234 : 277;
      const value = move.damage ?? "";
      const damage = metric(move.mark ? value.slice(0, -1) : value, regular);
      const end = move.mark ? 679.5 : 665.5;
      const damageLeft = 665.5 - damage.ink * 45 * 0.89;
      const right = move.damage ? damageLeft - 15 : 666;
      heading(move, {
        ink: [
          left,
          y,
          Math.min(right, left + name.ink * headingSize * 0.89),
          baseline + name.descent * headingSize,
        ],
        damage: [
          damageLeft,
          baseline - damage.ascent * 45,
          end,
          baseline + damage.descent * 45,
        ],
        badge: [130.5, baseline - 28.8, 295, baseline + 10.7],
        orbs: [108 - (count > 1 ? 41.65 : 0), baseline - 17.5, 41.65, 36],
      });
      const scale = Math.min(
        0.92,
        ...p.lines.map((l) => 532.5 / width(l) / size),
      );
      p.lines.forEach((tokens, i) =>
        line(
          tokens,
          133.5,
          baseline + p.gap + p.first + i * (size + 1),
          size,
          scale,
          i < p.lines.length - 1 ? 532.5 : undefined,
        ),
      );
      y += p.height + gap;
    }
    return;
  }
  throw Error("Move text does not fit");
}
