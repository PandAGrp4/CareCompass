// CDC's "Your Diabetes Care Team" article contains the exact headings below.
// Text fragments (supported in modern browsers) scroll to highlighted text.
// If unsupported, the CDC article still opens normally.
const CARE_TEAM = "https://www.cdc.gov/diabetes/treatment/diabetes-doctors.html";

const SECTIONS = Object.freeze({
  "Primary care provider": "Primary care provider (PCP)",
  "Endocrinologist": "Endocrinologist",
  "Registered dietitian": "Registered dietitian",
  "Eye care professional": "Ophthalmologist or optometrist",
  "Podiatrist": "Podiatrist",
  "Audiologist": "Audiologist",
  "Dentist": "Dentist",
  "Nephrologist": "Nephrologist",
  "Physical therapist": "Exercise specialist",
});

const RELATED = Object.freeze({
  // The CDC team page does not contain headings for these professions.
  // Link relevant CDC diabetes articles without misrepresenting their focus.
  "Neurologist": "https://www.cdc.gov/diabetes/diabetes-complications/effects-of-diabetes-brain.html",
  "Dermatologist": "https://www.cdc.gov/diabetes/signs-symptoms/diabetes-and-your-skin.html",
});

export function cdcSpecialistUrl(specialist) {
  if (RELATED[specialist]) return RELATED[specialist];
  const heading = SECTIONS[specialist];
  if (!heading) return CARE_TEAM;
  return `${CARE_TEAM}#:~:text=${encodeURIComponent(heading)}`;
}
