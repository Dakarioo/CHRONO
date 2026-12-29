import type { Direction } from '../kit/stage';
import { Stage } from './Stage';
import './tokens.css';
import './plate.css';

export const plate: Direction = {
  id: 'planche',
  className: 'plate',
  number: 3,
  name: 'Planche technique',
  idea: 'Une planche de publication : le circuit coté, des repères, des notes localisées.',
  Stage,
};
