import { readdirSync, readFileSync, statSync } from "node:fs";
import { join, relative } from "node:path";
import ts from "typescript";
import { expect, it } from "vitest";

const ROOT = process.cwd();
const glossary = readFileSync(join(ROOT, "docs/GLOSSARY.md"), "utf8");
const documented = new Set([...glossary.matchAll(/`([^`]+)`/g)].map((m) => m[1] ?? ""));

const ID_ATTRS = new Set(["data-testid", "aria-label", "testId"]);
const BUTTONS = new Set(["button", "Button"]);

type Found = { file: string; line: number; tag: string; attr: string | null; value: string | RegExp | null };

function files(dir: string): string[] {
  return readdirSync(dir).flatMap((f: string) => {
    const p = join(dir, f);
    return statSync(p).isDirectory() ? files(p) : f.endsWith(".tsx") ? [p] : [];
  });
}

/** "drawer-set-${d.key}" becomes /^drawer-set-.+$/ so expanded ids in the glossary satisfy it. */
function valueOf(init: ts.JsxAttributeValue | undefined): string | RegExp | null {
  if (!init) return null;
  if (ts.isStringLiteral(init)) return init.text;
  if (!ts.isJsxExpression(init) || !init.expression) return null;
  const e = init.expression;
  if (ts.isStringLiteral(e) || ts.isNoSubstitutionTemplateLiteral(e)) return e.text;
  if (ts.isTemplateExpression(e)) {
    const esc = (s: string) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
    const src = esc(e.head.text) + e.templateSpans.map((s) => ".+" + esc(s.literal.text)).join("");
    return new RegExp(`^${src}$`);
  }
  return null; // a plain variable: documented where its literal is written
}

function scan(file: string): Found[] {
  const sf = ts.createSourceFile(file, readFileSync(file, "utf8"), ts.ScriptTarget.Latest, true, ts.ScriptKind.TSX);
  const out: Found[] = [];
  const visit = (n: ts.Node) => {
    if (ts.isJsxOpeningElement(n) || ts.isJsxSelfClosingElement(n)) {
      const tag = n.tagName.getText(sf);
      const line = sf.getLineAndCharacterOfPosition(n.getStart(sf)).line + 1;
      const ids = n.attributes.properties.flatMap((p) =>
        ts.isJsxAttribute(p) && ID_ATTRS.has(p.name.getText(sf)) ? [{ attr: p.name.getText(sf), value: valueOf(p.initializer) }] : [],
      );
      for (const id of ids) out.push({ file, line, tag, ...id });
      const spreads = n.attributes.properties.some((p) => ts.isJsxSpreadAttribute(p));
      if (BUTTONS.has(tag) && !ids.length && !spreads) out.push({ file, line, tag, attr: null, value: null });
    }
    ts.forEachChild(n, visit);
  };
  visit(sf);
  return out;
}

const found = files(join(ROOT, "src")).filter((f) => !f.includes("/components/ui/")).flatMap(scan);
const where = (f: Found) => `${relative(ROOT, f.file)}:${f.line} <${f.tag}>`;

it("every button carries a data-testid or aria-label", () => {
  expect(found.filter((f) => f.attr === null).map(where)).toEqual([]);
});

it("every data-testid and aria-label is in docs/GLOSSARY.md", () => {
  const missing = found.flatMap((f) => {
    if (f.value === null) return [];
    const v = f.value;
    const ok = typeof v === "string" ? documented.has(v) : [...documented].some((d) => v.test(d));
    return ok ? [] : [`${where(f)} ${f.attr}=${String(v)}`];
  });
  expect(missing, "add a row to docs/GLOSSARY.md (put the id or label in `backticks`)").toEqual([]);
});
