export const TONES = ["neutral", "info", "violet", "ok", "warn", "gold", "fail", "quiet"] as const;
export type Tone = (typeof TONES)[number];

export const TONE_TEXT: Record<Tone, string> = {
  neutral: "text-ink", info: "text-ink", violet: "text-violet", ok: "text-ok",
  warn: "text-amber", gold: "text-gold", fail: "text-fail", quiet: "text-dim",
};

export const TONE_BORDER: Record<Tone, string> = {
  neutral: "border-line-strong", info: "border-dim/50", violet: "border-violet/50", ok: "border-ok/50",
  warn: "border-amber/50", gold: "border-gold/50", fail: "border-fail/50", quiet: "border-line border-dashed",
};

export const TONE_FILL: Record<Tone, string> = {
  neutral: "bg-mute", info: "bg-dim", violet: "bg-violet", ok: "bg-ok",
  warn: "bg-amber", gold: "bg-gold", fail: "bg-fail", quiet: "bg-mute",
};

export const TONE_VAR: Record<Tone, string> = {
  neutral: "var(--ink)", info: "var(--dim)", violet: "var(--violet)", ok: "var(--ok)",
  warn: "var(--amber)", gold: "var(--gold)", fail: "var(--fail)", quiet: "var(--dim)",
};
