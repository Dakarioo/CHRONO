import type { ComponentType } from 'react';
import type { Race } from '../../data/race';
import type { Clock } from '../../playback/clock';
import type { DirectionId, LabDispatch, LabUi } from '../state';

/** What a direction receives. It holds no state of its own about the race. */
export interface StageProps {
  race: Race;
  clock: Clock;
  ui: LabUi;
  dispatch: LabDispatch;
}

export interface Direction {
  id: DirectionId;
  /** Class of its root element, that carries its tokens. */
  className: string;
  number: number;
  name: string;
  /** The idea in one sentence, for the help of the laboratory. */
  idea: string;
  Stage: ComponentType<StageProps>;
}
