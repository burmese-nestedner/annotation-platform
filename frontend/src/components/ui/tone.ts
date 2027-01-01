export type Tone =
  | "primary"
  | "violet"
  | "blue"
  | "cyan"
  | "amber"
  | "pink"
  | "red"
  | "green"
  | "orange"
  | "slate"
  | "fuchsia";

export const toneClass = (tone: Tone): string => `tone-${tone}`;

// entity colours stored in the database (catalog + picker swatches) -> tone
const HEX_TONES: Record<string, Tone> = {
  "#a78bfa": "violet",
  "#60a5fa": "blue",
  "#22d3ee": "cyan",
  "#fbbf24": "amber",
  "#f472b6": "pink",
  "#f87171": "red",
  "#34d399": "green",
  "#fb923c": "orange",
  "#94a3b8": "slate",
  "#e879f9": "fuchsia",
};
const FALLBACK: Tone[] = ["violet", "blue", "amber", "green", "pink", "red", "cyan", "orange", "fuchsia", "slate"];

/** Tone for an entity colour; unknown or missing colours cycle through the palette by index. */
export const toneForColor = (color: string | null | undefined, index = 0): Tone =>
  (color && HEX_TONES[color.toLowerCase()]) || FALLBACK[index % FALLBACK.length];
