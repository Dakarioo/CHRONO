/** What the visitor of the laboratory has chosen. The time belongs to the clock. */

import type { Attempt } from '../data/format';
import type { Race } from '../data/race';
import { attemptNear } from './facts';

export const DIRECTION_IDS = ['mur', 'chronometrie', 'planche', 'affiche'] as const;
export type DirectionId = (typeof DIRECTION_IDS)[number];

export const SCREENS = [
  { id: 'course', letter: 'A', name: 'Course complète' },
  { id: 'depassement', letter: 'B', name: 'Dépassement' },
  { id: 'resultats', letter: 'C', name: 'Résultats' },
] as const;
export type ScreenId = (typeof SCREENS)[number]['id'];

/** Widths at which a direction can be tried, in pixels. `0` takes the whole window. */
export const WIDTHS = [
  { px: 0, name: 'Fenêtre' },
  { px: 1280, name: 'Portable' },
  { px: 820, name: 'Tablette' },
  { px: 390, name: 'Téléphone' },
] as const;

export interface LabUi {
  direction: DirectionId;
  /** Second direction, shown beside the first one. */
  beside: DirectionId | null;
  screen: ScreenId;
  /** Selected car, by its rank among the starters. */
  car: number;
  attempt: Attempt | null;
  /** Selected event of the journal, by its identifier. */
  event: number | null;
  /** Whether the map of the race follows the selected car, and the one of the attempt its cars. */
  follow: boolean;
  near: boolean;
  /** Only the direction, without the bar of the laboratory. */
  bare: boolean;
  width: number;
}

export type LabAction =
  | { type: 'direction'; id: DirectionId }
  | { type: 'beside'; id: DirectionId | null }
  /** `attempt` is the one to show, when the screen of the attempts is opened. */
  | { type: 'screen'; id: ScreenId; attempt?: Attempt | null }
  | { type: 'car'; car: number }
  | { type: 'attempt'; attempt: Attempt; car: number }
  | { type: 'event'; id: number; car: number; attempt: Attempt | null }
  | { type: 'follow' }
  | { type: 'near' }
  | { type: 'bare'; on: boolean }
  | { type: 'width'; px: number };
export type LabDispatch = (action: LabAction) => void;

const after = (id: DirectionId): DirectionId =>
  DIRECTION_IDS[(DIRECTION_IDS.indexOf(id) + 1) % DIRECTION_IDS.length];

/** An event without a car, or a car that did not start, leaves the selection as it is. */
const known = (car: number, ui: LabUi): number => (car >= 0 ? car : ui.car);

export function reduceLab(ui: LabUi, action: LabAction): LabUi {
  switch (action.type) {
    case 'direction':
      // The same direction twice would compare nothing: the two sides are exchanged.
      return {
        ...ui,
        direction: action.id,
        beside: ui.beside === action.id ? ui.direction : ui.beside,
      };
    case 'beside': {
      if (action.id === null) return { ...ui, beside: null };
      return action.id === ui.direction
        ? { ...ui, direction: ui.beside ?? after(action.id), beside: action.id }
        : { ...ui, beside: action.id };
    }
    case 'screen':
      return { ...ui, screen: action.id, attempt: action.attempt ?? ui.attempt };
    case 'car':
      return { ...ui, car: known(action.car, ui) };
    case 'attempt':
      return { ...ui, attempt: action.attempt, car: action.car, screen: 'depassement' };
    case 'event':
      return {
        ...ui,
        event: action.id,
        car: known(action.car, ui),
        attempt: action.attempt ?? ui.attempt,
      };
    case 'follow':
      return { ...ui, follow: !ui.follow };
    case 'near':
      return { ...ui, near: !ui.near };
    case 'bare':
      return { ...ui, bare: action.on };
    case 'width':
      return { ...ui, width: action.px };
  }
}

/**
 * Attempt with which the laboratory opens, by a rule and not by taste: the first one that succeeds
 * against a car of the same lap once the field has gone through a whole lap.
 */
export function openingAttempt(race: Race): Attempt | null {
  const lap = Math.max(...race.laps.map((car) => car.laps[0]?.end_s ?? 0));
  return (
    race.attempts.find(
      (item) => item.started_s > lap && !item.lapping && item.outcome === 'success',
    ) ?? attemptNear(race, lap)
  );
}

// Address ---------------------------------------------------------------------------------------

/** Choices written in an address, so that a view can be found again or sent to someone. */
export function readAddress(race: Race, search: string): { ui: LabUi; time: number } {
  const query = new URLSearchParams(search);
  const known = <T extends string>(name: string, values: readonly T[]): T | undefined =>
    values.find((value) => value === query.get(name));
  const opening = openingAttempt(race);
  const asked = Number(query.get('tentative'));
  const attempt = race.attempts.find((item) => item.id === asked) ?? null;
  const direction = known('direction', DIRECTION_IDS) ?? 'mur';
  const beside = known('face', DIRECTION_IDS) ?? null;
  const number = Number(query.get('voiture'));
  const car = race.starters.findIndex((item) => item.number === number);
  const shown = attempt ?? opening;
  const time = query.has('t') ? Number(query.get('t')) : (shown?.level_s ?? shown?.started_s ?? 0);
  return {
    time: Number.isFinite(time) ? Math.min(race.duration, Math.max(0, time)) : 0,
    ui: {
      direction,
      beside: beside === direction ? null : beside,
      screen:
        known(
          'ecran',
          SCREENS.map((screen) => screen.id),
        ) ?? 'course',
      car: car >= 0 ? car : (race.ranks.get(shown?.attacker ?? '') ?? 0),
      attempt: shown,
      event: null,
      follow: false,
      near: true,
      bare: query.has('plein'),
      width: WIDTHS.find((item) => item.px === Number(query.get('largeur')))?.px ?? 0,
    },
  };
}

export function addressOf(race: Race, ui: LabUi, time: number): string {
  const query = new URLSearchParams({ direction: ui.direction, ecran: ui.screen });
  if (ui.beside) query.set('face', ui.beside);
  query.set('t', String(Math.round(time * 1000) / 1000));
  query.set('voiture', String(race.starters[ui.car].number));
  if (ui.attempt) query.set('tentative', String(ui.attempt.id));
  if (ui.width) query.set('largeur', String(ui.width));
  if (ui.bare) query.set('plein', '');
  return `?${query}`;
}
