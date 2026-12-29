/** Events of the whole race on the time line, for the decoration under the slider. */

import type { Race } from '../../data/race';
import { type IconName, iconOf } from './icons';

export interface Mark {
  id: number;
  /** Share of the race, from 0 to 1. */
  at: number;
  sign: IconName;
  lapping: boolean;
}

export function marksOfRace(race: Race): Mark[] {
  return race.events
    .filter((event) =>
      ['overtake', 'overtake_failed', 'off_track', 'best_lap'].includes(event.type),
    )
    .map((event) => ({
      id: event.id,
      at: event.time_s / race.duration,
      sign: iconOf(event.type),
      lapping: event.data.lapping === true,
    }));
}

/** Times at which the leader completes its laps, as shares of the race. */
export function lapMarks(race: Race): { lap: number; at: number }[] {
  const winner = race.result.classification[0]?.car;
  const own = race.laps.find((item) => item.car === winner);
  return (own?.laps ?? []).map((lap) => ({ lap: lap.lap, at: lap.end_s / race.duration }));
}
