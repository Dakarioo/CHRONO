import type { Direction } from '../kit/stage';
import { Stage } from './Stage';
import './tokens.css';
import './timing.css';

export const timing: Direction = {
  id: 'chronometrie',
  className: 'timing',
  number: 2,
  name: 'Chronométrie',
  idea: 'Le temps comme matière : une règle qui défile, des écarts que l’on mesure.',
  Stage,
};
