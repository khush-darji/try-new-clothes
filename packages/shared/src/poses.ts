import type { Pose } from "./schemas";

/** Poses offered in the pose picker (TNC-27). "original" is the default: the user's own pose. */
export const POSE_OPTIONS: ReadonlyArray<{ value: Pose; label: string; glyph: string }> = [
  { value: "original", label: "Keep my pose", glyph: "🙂" },
  { value: "standing-front", label: "Standing, front", glyph: "🧍" },
  { value: "standing-3q", label: "Standing, three-quarter", glyph: "🕴️" },
  { value: "walking", label: "Walking", glyph: "🚶" },
  { value: "sitting", label: "Sitting", glyph: "🪑" },
];

export const POSE_BODY_NOTE = "Only your pose changes. Your face and your body size and shape always stay exactly as they are.";
