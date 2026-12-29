/** Numbers and words as the user reads them. */

const NONE = '–';

export function fixed(value: number, digits: number): string {
  return Number.isFinite(value)
    ? value.toLocaleString('fr-FR', {
        minimumFractionDigits: digits,
        maximumFractionDigits: digits,
      })
    : NONE;
}

/** `1:02,3`. The value is cut, not rounded: the clock never shows an instant to come. */
export function clockTime(seconds: number, digits = 1): string {
  const unit = 10 ** digits;
  const whole = Math.floor(seconds * unit + 1e-6);
  const minutes = Math.floor(whole / (60 * unit));
  const rest = (whole - minutes * 60 * unit) / unit;
  return `${minutes}:${fixed(rest, digits).padStart(digits ? 3 + digits : 2, '0')}`;
}

/** `1:02,698`, rounded to the millisecond like the tables of the engine. */
export function lapTime(seconds: number | null): string {
  return seconds === null ? NONE : clockTime(Math.round(seconds * 1000) / 1000, 3);
}

export function laps(count: number): string {
  return `${count} tour${count > 1 ? 's' : ''}`;
}

/** Gap of the provisional classification: laps from one lap behind, seconds before. */
export function gapText(position: number, lapsDown: number, gap: number): string {
  if (position === 1) return 'Leader';
  if (lapsDown >= 1) return `+${laps(lapsDown)}`;
  return Number.isNaN(gap) ? NONE : `+${fixed(gap, 3)}`;
}

export const speed = (mps: number): string => `${fixed(mps * 3.6, 1)} km/h`;

export const STATUS: Record<string, string> = {
  running: 'En course',
  finished: 'Arrivé',
  classified: 'Classé',
  retired: 'Abandon',
  not_started: 'Non-partant',
  not_classified: 'Non classé',
};

/** What a car is doing, from the column `state` of the positions. */
export const STATE: Record<string, string> = {
  grid: 'Sur la grille',
  launch: 'Départ',
  return: 'Revient sur l’axe',
  attack: 'Attaque',
  free: 'Libre',
  behind: 'Derrière une voiture',
  held: 'Retenue par le trafic',
  finished: 'Arrivée',
  retired: 'Abandon',
};

export const MISTAKE: Record<string, string> = {
  late_braking: 'freinage tardif',
  slide: 'glissade',
  off_track: 'sortie de piste',
  retired: 'perte de contrôle',
};

/** Word of a table, or the raw code: something unknown is shown, never hidden. */
export const word = (table: Record<string, string>, code: string): string => table[code] ?? code;
