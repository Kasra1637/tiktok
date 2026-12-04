import { templateComparison } from "./templateComparison";

test("points to the story differences when the opening is shared", () => {
  const options = [
    { angle_scene: { shape: "A brief head shake.", development: "A memory contrast succeeds." } },
    { angle_scene: { shape: "A brief head shake", development: "One forgotten moment comes back." } },
  ];
  expect(templateComparison(options)).toMatch(/share the same opening.*Develops as/);
});

test("does not invent distinct stories for two renamed copies", () => {
  const option = { opening_structure: "Start with a head shake.", middle_structure: "Stop on a forgotten detail." };
  expect(templateComparison([{ template: { ...option, name: "First" } }, { template: { ...option, name: "Second" } }]))
    .toMatch(/same opening and story/);
  expect(templateComparison([{ template: option }])).toBe("");
  expect(templateComparison([{ template: option }, { template: { opening_structure: "Lift the notebook." } }])).toBe("");
});
