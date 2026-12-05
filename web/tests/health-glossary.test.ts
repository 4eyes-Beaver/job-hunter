import { readFileSync } from "node:fs";
import { expect, it } from "vitest";
import { CHECK_TEXT, CHECKS } from "../src/domain/health";

it("has a glossary row per check id with the UI title", () => {
  const doc = readFileSync(new URL("../docs/GLOSSARY.md", import.meta.url), "utf8");
  for (const c of CHECKS) expect(doc, `add ${c} to docs/GLOSSARY.md`).toContain(`| \`${c}\` | ${CHECK_TEXT[c].title} |`);
});
