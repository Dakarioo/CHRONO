/** What the user has chosen on the screen of a race. The time belongs to the clock. */

import type { Attempt } from '../data/format';
import { GROUPS, type Group } from '../events/describe';
import type { Layers } from '../rendering/renderer';

export type Tab = 'car' | 'events' | 'overtakes' | 'moments';

export interface Ui {
  /** Ranks among the starters. */
  selected: number | null;
  compared: number | null;
  follow: boolean;
  tab: Tab;
  results: boolean;
  layers: Layers;
  /** Attempt being watched again. */
  watched: Attempt | null;
  /** Filters of the journal: a car, by identifier, and the groups of events that are shown. */
  eventCar: string | null;
  groups: ReadonlySet<Group>;
  /** Times kept to compare the classification at different moments. */
  moments: readonly number[];
}

export const MOST_MOMENTS = 4;

export const initialUi = (selected: number | null): Ui => ({
  selected,
  compared: null,
  follow: false,
  tab: 'car',
  results: false,
  layers: { axis: false, sectors: true, corners: true, grid: true },
  watched: null,
  eventCar: null,
  groups: new Set(Object.keys(GROUPS) as Group[]),
  moments: [],
});

export type Action =
  | { type: 'select'; car: number | null }
  | { type: 'compare'; car: number | null }
  | { type: 'follow'; on: boolean }
  | { type: 'tab'; tab: Tab }
  | { type: 'results'; on: boolean }
  | { type: 'layer'; layer: keyof Layers }
  | { type: 'watch'; attempt: Attempt; attacker: number }
  | { type: 'unwatch' }
  | { type: 'eventCar'; car: string | null }
  | { type: 'group'; group: Group }
  | { type: 'addMoment'; time: number }
  | { type: 'removeMoment'; time: number };

export type Dispatch = (action: Action) => void;

export function reduce(ui: Ui, action: Action): Ui {
  switch (action.type) {
    case 'select':
      return {
        ...ui,
        selected: action.car,
        compared: ui.compared === action.car ? null : ui.compared,
        follow: ui.follow && action.car !== null,
        watched: null,
      };
    case 'compare':
      return { ...ui, compared: action.car === ui.selected ? null : action.car };
    case 'follow':
      return { ...ui, follow: action.on && (ui.selected !== null || ui.watched !== null) };
    case 'tab':
      return { ...ui, tab: action.tab, results: false };
    case 'results':
      return { ...ui, results: action.on };
    case 'layer':
      return { ...ui, layers: { ...ui.layers, [action.layer]: !ui.layers[action.layer] } };
    case 'watch':
      return {
        ...ui,
        watched: action.attempt,
        selected: action.attacker,
        compared: null,
        follow: true,
        results: false,
      };
    case 'unwatch':
      return { ...ui, watched: null, follow: false };
    case 'eventCar':
      return { ...ui, eventCar: action.car };
    case 'group': {
      const groups = new Set(ui.groups);
      if (!groups.delete(action.group)) groups.add(action.group);
      return { ...ui, groups };
    }
    case 'addMoment': {
      if (ui.moments.includes(action.time)) return ui;
      const moments = [...ui.moments, action.time].slice(-MOST_MOMENTS);
      return { ...ui, moments: moments.sort((a, b) => a - b) };
    }
    case 'removeMoment':
      return { ...ui, moments: ui.moments.filter((time) => time !== action.time) };
  }
}
