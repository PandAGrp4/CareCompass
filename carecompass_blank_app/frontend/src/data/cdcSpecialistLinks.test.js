import test from "node:test";
import assert from "node:assert/strict";
import { cdcSpecialistUrl } from "./cdcSpecialistLinks.js";

const careTeam = "https://www.cdc.gov/diabetes/treatment/diabetes-doctors.html";
const headings = {
  "Primary care provider": "Primary care provider (PCP)",
  "Endocrinologist": "Endocrinologist",
  "Registered dietitian": "Registered dietitian",
  "Eye care professional": "Ophthalmologist or optometrist",
  "Podiatrist": "Podiatrist",
  "Audiologist": "Audiologist",
  "Dentist": "Dentist",
  "Nephrologist": "Nephrologist",
  "Physical therapist": "Exercise specialist",
};

for (const [specialist, heading] of Object.entries(headings)) {
  test(`CDC explanation jumps to ${specialist}`, () => {
    const url = cdcSpecialistUrl(specialist);
    assert.ok(url.startsWith(careTeam + "#:~:text="));
    assert.equal(decodeURIComponent(url.split("#:~:text=")[1]), heading);
  });
}
test("Neurologist goes to CDC diabetes and brain resource", () => {
  assert.equal(
    cdcSpecialistUrl("Neurologist"),
    "https://www.cdc.gov/diabetes/diabetes-complications/effects-of-diabetes-brain.html"
  );
});
test("Dermatologist goes to CDC diabetes and skin resource", () => {
  assert.equal(
    cdcSpecialistUrl("Dermatologist"),
    "https://www.cdc.gov/diabetes/signs-symptoms/diabetes-and-your-skin.html"
  );
});
