/** The four directions, in the order in which they were asked for. The order is not a ranking. */

import type { Direction } from './kit/stage';
import { plate } from './plate';
import { poster } from './poster';
import { timing } from './timing';
import { wall } from './wall';

export const DIRECTIONS: readonly Direction[] = [wall, timing, plate, poster];

export const directionOf = (id: string): Direction =>
  DIRECTIONS.find((item) => item.id === id) ?? DIRECTIONS[0];
