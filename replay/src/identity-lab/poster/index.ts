import type { Direction } from '../kit/stage';
import { Stage } from './Stage';
import './tokens.css';
import './poster.css';

export const poster: Direction = {
  id: 'affiche',
  className: 'poster',
  number: 4,
  name: 'Affiche de Grand Prix',
  idea: 'Une affiche qui bouge : des numéros géants, des aplats, un circuit devenu signe.',
  Stage,
};
