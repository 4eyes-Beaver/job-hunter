import type { Tone } from "./tone";

export const TIER_HIGH = 60;
export const TIER_MID = 40;

export const TIERS = ["top", "highlight", "review", "below"] as const;
export type Tier = (typeof TIERS)[number];

export const TIER_LOOK: Record<Tier, { label: string; tone: Tone; rule: string }> = {
  top: { label: "Top match", tone: "ok", rule: `ANZSCO and fit both above ${TIER_HIGH}` },
  highlight: { label: "Highlight", tone: "gold", rule: `ANZSCO or fit above ${TIER_HIGH}` },
  review: { label: "Review", tone: "violet", rule: `ANZSCO and fit both above ${TIER_MID}` },
  below: { label: "Below", tone: "quiet", rule: `Not above ${TIER_MID} on both scores` },
};

const above = (score: number | null | undefined, limit: number): boolean => score != null && score > limit;

export function matchTier(anzsco: number | null | undefined, fit: number | null | undefined): Tier {
  if (above(anzsco, TIER_HIGH) && above(fit, TIER_HIGH)) return "top";
  if (above(anzsco, TIER_HIGH) || above(fit, TIER_HIGH)) return "highlight";
  if (above(anzsco, TIER_MID) && above(fit, TIER_MID)) return "review";
  return "below";
}

export function isTier(v: unknown): v is Tier {
  return TIERS.some((t) => t === v);
}
