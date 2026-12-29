/** Colours of the canvases. Checked for colour vision deficiencies on the dark surface. */

export const COLOURS = {
  surface: '#14171c',
  asphalt: '#30353d',
  edge: '#c3c8d0',
  axis: '#7d8592',
  sector: '#9aa3b2',
  text: '#efefef',
  muted: '#a7aebb',
  ink: '#0b0b0b',
  selected: '#ffffff',
  compared: '#9887ef',
  attack: '#fbb315',
  gone: '#8b929e',
} as const;

/** One colour for each model of car, in this order. No fourth hue stays distinct from these three. */
const MODELS = ['#338ced', '#e76624', '#00a888'];
const OTHER = '#9c9c9c';

/** Colour of each model of the race. The number of a car, always shown, is what identifies it. */
export function modelColours(models: readonly string[]): Map<string, string> {
  return new Map([...new Set(models)].sort().map((id, rank) => [id, MODELS[rank] ?? OTHER]));
}
