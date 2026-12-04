const normalized = (text) => String(text || "").toLowerCase().replace(/[\p{P}\s]+/gu, " ").trim();

export function templateComparison(recommendations) {
  if (recommendations.length < 2) return "";
  const openings = recommendations.map(({ angle_scene, template }) =>
    normalized(angle_scene?.shape || template?.opening_structure)
  );
  if (!openings[0] || !openings.every((opening) => opening === openings[0])) return "";
  const developments = recommendations.map(({ angle_scene, template }) =>
    normalized(angle_scene?.development || template?.middle_structure || template?.continuation_structure)
  );
  if (developments.every((development) => development === developments[0])) {
    return "These options show the same opening and story. Regenerate if you want a different take.";
  }
  return developments.every(Boolean)
    ? "These options share the same opening. Compare Develops as to choose how the story moves toward your demo."
    : "These options share the same opening. Compare the story details below.";
}
