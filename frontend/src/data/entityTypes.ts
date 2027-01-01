// Entity type options for the wizard; the catalog itself comes from GET /api/entity-type-catalog.

export interface EntityTypeOption {
  code: string;
  label: string;
  color: string; // hex, matches entity_types.color
  group?: string | null;
}

// Swatches from the Figma "Add Custom Entity" row.
export const ENTITY_COLORS = [
  "#a78bfa",
  "#60a5fa",
  "#fbbf24",
  "#34d399",
  "#f472b6",
  "#f87171",
  "#22d3ee",
  "#fb923c",
  "#94a3b8",
  "#e879f9",
];
