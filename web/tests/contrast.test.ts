import { readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";

const SRC = join(process.cwd(), "src");
const css = readFileSync(join(SRC, "styles/tokens.css"), "utf8");

function block(selector: string): Record<string, string> {
  const start = css.indexOf(selector);
  const body = css.slice(css.indexOf("{", start) + 1, css.indexOf("}", start));
  const out: Record<string, string> = {};
  for (const m of body.matchAll(/--([\w-]+):\s*(#[0-9a-f]{6})/gi)) if (m[1] && m[2]) out[m[1]] = m[2];
  return out;
}

const lum = (hex: string): number => {
  const ch = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255);
  const [r = 0, g = 0, b = 0] = ch.map((c) => (c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4));
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
};
const hue = (hex: string): number => {
  const [r = 0, g = 0, b = 0] = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255);
  const max = Math.max(r, g, b), min = Math.min(r, g, b), d = max - min;
  if (d === 0) return 0;
  const h = max === r ? ((g - b) / d) % 6 : max === g ? (b - r) / d + 2 : (r - g) / d + 4;
  return (h * 60 + 360) % 360;
};
const hueGap = (a: string, b: string): number => {
  const d = Math.abs(hue(a) - hue(b));
  return Math.min(d, 360 - d);
};
export const ratio = (a: string, b: string): number => {
  const [hi, lo] = [lum(a), lum(b)].sort((x, y) => y - x);
  return ((hi ?? 0) + 0.05) / ((lo ?? 0) + 0.05);
};

const TEXT = ["ink", "dim", "selected", "action", "data", "ok", "fail", "amber", "gold", "violet"];
const SURFACES = ["bg", "rail", "panel", "card", "card-2", "row-hover", "row-selected"];

describe.each([
  ["dark", '[data-theme="dark"]'],
  ["light", '[data-theme="light"]'],
])("%s theme", (_name, selector) => {
  const t = block(selector);
  const pairs = TEXT.flatMap((fg) => SURFACES.map((bg) => [fg, bg] as const));
  it.each(pairs)("--%s on --%s is at least 4.5:1", (fg, bg) => {
    const [f, b] = [t[fg], t[bg]];
    expect(f && b, `missing token ${fg} or ${bg}`).toBeTruthy();
    expect(ratio(f ?? "", b ?? "")).toBeGreaterThanOrEqual(4.5);
  });
  it.each([
    ["selected-ink", "selected"],
    ["action-ink", "action"],
    ["ok-ink", "ok"],
  ])("--%s on --%s (filled chip or button) is at least 4.5:1", (fg, bg) => {
    expect(ratio(t[fg] ?? "", t[bg] ?? "")).toBeGreaterThanOrEqual(4.5);
  });
  it.each(SURFACES.flatMap((bg) => ["line-strong", "selected", "action"].map((fg) => [fg, bg] as const)))(
    "border --%s on --%s is at least 3:1",
    (fg, bg) => {
      const [f, b] = [t[fg], t[bg]];
      expect(f && b, `missing token ${fg} or ${bg}`).toBeTruthy();
      expect(ratio(f ?? "", b ?? "")).toBeGreaterThanOrEqual(3);
    },
  );
  it("--line stays a hairline: under 3:1, so it is never the only edge of a control", () => {
    expect(ratio(t.line ?? "", t.bg ?? "")).toBeLessThan(3);
  });
  it("--action and --selected are two steps of one accent hue (Ops Deck: a single accent)", () => {
    expect(t.action).not.toEqual(t.selected);
    expect(hueGap(t.action ?? "", t.selected ?? "")).toBeLessThan(12);
  });
  it("the accent hue is not a status hue: it stays apart from --ok, --amber and --fail", () => {
    for (const role of ["ok", "amber", "fail"]) expect(hueGap(t.selected ?? "", t[role] ?? "")).toBeGreaterThan(25);
  });
});

function files(dir: string): string[] {
  return readdirSync(dir).flatMap((f: string) => {
    const p = join(dir, f);
    return statSync(p).isDirectory() ? files(p) : /\.tsx?$/.test(f) ? [p] : [];
  });
}

it("never uses --mute for text (it is under 4.5:1 by design)", () => {
  const offenders = files(SRC).filter((f) => /\btext-mute\b/.test(readFileSync(f, "utf8")));
  expect(offenders).toEqual([]);
});

it("no source uses the old --accent token (split into --selected, --action, --data)", () => {
  const old = /\b(text|bg|border|stroke|fill)-accent\b|var\(--accent\)|accent-\(--accent\)/;
  const offenders = files(SRC).filter((f) => old.test(readFileSync(f, "utf8")));
  expect(offenders).toEqual([]);
});

it("no source uses the retired --magenta token (the JEV node uses the accent)", () => {
  const offenders = files(SRC).filter((f) => /magenta/.test(readFileSync(f, "utf8")));
  expect(offenders).toEqual([]);
});

it("the scanlines switch off under reduced motion and reduced transparency", () => {
  const index = readFileSync(join(SRC, "index.css"), "utf8");
  for (const q of ["prefers-reduced-motion: reduce", "prefers-reduced-transparency: reduce"]) {
    const at = index.indexOf(q);
    expect(at, q).toBeGreaterThan(-1);
    expect(index.slice(at, at + 400)).toMatch(/\.lamp-head::after \{ display: none; \}/);
  }
});

it("Tone class maps live in src/domain/tone.ts only", () => {
  const dup = /Record<Tone, string>/;
  const offenders = files(SRC).filter((f) => !f.endsWith("tone.ts") && dup.test(readFileSync(f, "utf8")));
  expect(offenders).toEqual([]);
});
