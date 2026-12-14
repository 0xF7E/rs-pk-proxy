import type { Card } from "./render";

export type Facts = {
  category: string;
  subtypes: string[];
  types?: string[];
  hp?: number;
  retreat?: number;
  weak?: string[];
  resist?: string[];
  has?: string[];
  evolves?: string;
  artist?: string;
  rarity?: string;
  ref?: string[];
  text?: string;
  move?: string[];
};

export const fold = (s: string) =>
  s
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .replace(/’/g, "'")
    .toLowerCase()
    .trim();
const key = (s: string) => fold(s).replace(/[\s-]/g, "");
type Test = (c: Card) => boolean;
const contains = (list: string[] | undefined, value: string) =>
  list?.some((s) => key(s) === value) ?? false;

function term(raw: string): Test {
  const match = /^([a-z]+)(:|>=|<=|=|<|>)(.*)$/i.exec(raw);
  const field = match?.[1].toLowerCase() ?? "name";
  const op = match?.[2] ?? ":";
  const value = fold((match?.[3] ?? raw).replace(/^"|"$/g, ""));
  if (!value) throw Error(`Enter a value for ${field}`);
  const v = key(value);
  if (field === "hp" || field === "retreat") {
    if (!/^\d+$/.test(value)) throw Error(`Enter a number for ${field}`);
    const n = Number(value);
    return ({ facts }) => {
      const x = facts[field];
      if (x === undefined) return false;
      switch (op) {
        case ">":
          return x > n;
        case "<":
          return x < n;
        case ">=":
          return x >= n;
        case "<=":
          return x <= n;
        default:
          return x === n;
      }
    };
  }
  if (op !== ":" && op !== "=") throw Error(`Use ${field}:value`);
  switch (field) {
    case "name":
      return (c) => fold(c.name).includes(value) || fold(c.id) === value;
    case "set":
      return (c) =>
        [c.code, c.set, c.id.split("-")[0]].some((s) => key(s) === v);
    case "type":
      return (c) => contains(c.facts.types, v) || key(c.facts.category) === v;
    case "category":
      return (c) => key(c.facts.category) === v;
    case "is":
      return (c) =>
        contains(c.facts.subtypes, v === "goldstar" ? "star" : v) ||
        key(c.facts.category) === v;
    case "stage":
      return (c) =>
        c.facts.category === "Pokemon" &&
        contains(c.facts.subtypes, /^[12]$/.test(v) ? "stage" + v : v);
    case "weak":
    case "resist":
    case "ref":
      return (c) => contains(c.facts[field], v);
    case "evolves":
      return (c) => key(c.facts.evolves ?? "") === v;
    case "rarity":
      return (c) => key(c.facts.rarity ?? "") === v;
    case "artist":
    case "text":
      return (c) => fold(c.facts[field] ?? "").includes(value);
    case "move":
      return (c) => c.facts.move?.some((s) => fold(s).includes(value)) ?? false;
    case "has":
      return (c) =>
        contains(c.facts.has, v.startsWith("poke") ? v : "poke" + v);
    case "legal":
      if (v !== "render") throw Error("Use legal:render");
      return (c) => !c.unsupported;
    default:
      throw Error(`Unknown filter “${field}”`);
  }
}

// Quoted values can contain spaces and parentheses. Negation binds before
// adjacent terms (AND), which bind before OR.
export function query(input: string): Test {
  const tokens = input.match(/[-−()]|(?:[^\s()"]+|"[^"]*")+/g) ?? [];
  if ((input.match(/"/g)?.length ?? 0) % 2)
    throw Error("Close the quotation mark");
  let i = 0;
  function and(depth: number): Test {
    const group: Test[] = [];
    while (i < tokens.length && tokens[i] !== ")" && !/^or$/i.test(tokens[i])) {
      const negative = tokens[i] === "-" || tokens[i] === "−";
      if (negative) i++;
      const token = tokens[i++];
      if (!token || token === ")" || /^or$/i.test(token))
        throw Error("Expected a filter");
      let test: Test;
      if (token === "(") {
        if (depth >= 30) throw Error("Too many nested groups");
        test = or(depth + 1);
        if (tokens[i++] !== ")") throw Error("Close the parenthesis");
      } else {
        test = term(token);
      }
      group.push(negative ? (c) => !test(c) : test);
    }
    if (!group.length) throw Error("Expected a filter");
    return (c) => group.every((test) => test(c));
  }
  function or(depth: number): Test {
    const choices = [and(depth)];
    while (/^or$/i.test(tokens[i])) {
      i++;
      choices.push(and(depth));
    }
    return (c) => choices.some((test) => test(c));
  }
  const test = or(0);
  if (i !== tokens.length) throw Error("Unexpected closing parenthesis");
  return test;
}

export const hasSyntax = (s: string) => /[":=<>]|(^|\s)[−-]|\sOR\s/i.test(s);
