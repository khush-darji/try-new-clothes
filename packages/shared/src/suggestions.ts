import type { SuggestionItem } from "./schemas";

/** TNC-30: the sections shown in the suggestions UI, in display order. */
export type SuggestionSectionId = "matching" | "summer" | "winter" | "shoes" | "accessories" | "hairstyle";

export const SUGGESTION_SECTION_TITLES: Record<SuggestionSectionId, string> = {
  matching: "Matching pieces",
  summer: "Summer layers",
  winter: "Winter layers",
  shoes: "Shoes",
  accessories: "Accessories",
  hairstyle: "Hairstyle",
};

const ORDER: SuggestionSectionId[] = ["matching", "summer", "winter", "shoes", "accessories", "hairstyle"];

export function suggestionSection(item: SuggestionItem): SuggestionSectionId {
  if (item.kind === "hairstyle") return "hairstyle";
  if (item.kind === "shoes") return "shoes";
  if (item.kind === "accessory") return "accessories";
  if (item.season === "summer") return "summer";
  if (item.season === "winter") return "winter";
  return "matching";
}

/** Groups suggestions into the fixed section order; empty sections are omitted. */
export function groupSuggestions(items: SuggestionItem[]): { id: SuggestionSectionId; title: string; items: SuggestionItem[] }[] {
  return ORDER.map((id) => ({
    id,
    title: SUGGESTION_SECTION_TITLES[id],
    items: items.filter((i) => suggestionSection(i) === id),
  })).filter((s) => s.items.length > 0);
}

/** TNC-32: hairstyles can be previewed on my own photo (hair only; the face stays). */
export function canPreviewHairstyle(item: SuggestionItem): boolean {
  return item.kind === "hairstyle";
}

/** TNC-31: clothes and shoes can be tried on from a suggestion; accessories and hairstyles can't yet. */
export function canTrySuggestion(item: SuggestionItem): boolean {
  return item.kind === "top" || item.kind === "bottom" || item.kind === "outerwear" || item.kind === "shoes";
}
