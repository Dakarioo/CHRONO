import type { Direction } from '../kit/stage';
import { Stage } from './Stage';
import './tokens.css';
import './wall.css';

export const wall: Direction = {
  id: 'mur',
  className: 'wall',
  number: 1,
  name: 'Mur des stands',
  idea: 'Un poste de travail d’ingénieur : des états, des chiffres, des décisions.',
  Stage,
};
