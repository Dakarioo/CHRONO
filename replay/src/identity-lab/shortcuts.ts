import { useEffect } from 'react';
import { sequenceOf } from '../events/Overtakes';
import { commandFor } from '../playback/shortcuts';
import { rowsAt } from './facts';
import type { StageProps } from './kit/stage';
import { DIRECTION_IDS, SCREENS, type ScreenId } from './state';

export const LAB_SHORTCUTS: readonly [string, string][] = [
  ['1 2 3 4', 'Direction'],
  ['A B C', 'Écran'],
  ['D', 'Comparer deux directions, ou une seule'],
  ['F', 'Plein écran'],
  ['J K', 'Voiture suivante ou précédente du classement'],
  ['R', 'Relire la tentative'],
];

/** Rank of a key among 1 to 4, on any keyboard: the row of digits needs Shift on a French one. */
const digit = ({ code }: KeyboardEvent): number =>
  /^(Digit|Numpad)[1-4]$/.test(code) ? Number(code.at(-1)) - 1 : -1;

interface Options extends StageProps {
  /** The keys of one letter can be switched off: they may disturb a voice control. */
  letters: boolean;
  onBare: (on: boolean) => void;
  onScreen: (id: ScreenId) => void;
}

/** Keys of the laboratory, then those of the viewer: the clock answers as in CHRONO Replay. */
export function useLabShortcuts(options: Options): void {
  const { race, clock, ui, dispatch, letters, onBare, onScreen } = options;
  useEffect(() => {
    let byPointer = false;
    const pointer = () => {
      byPointer = true;
    };
    const lab = (event: KeyboardEvent): (() => void) | null => {
      const rank = digit(event);
      if (rank >= 0) return () => dispatch({ type: 'direction', id: DIRECTION_IDS[rank] });
      const key = event.key.toLowerCase();
      const screen = SCREENS.find((item) => item.letter.toLowerCase() === key);
      if (screen) {
        return () => onScreen(screen.id);
      }
      const move = (by: number) => () => {
        const rows = rowsAt(race, race.history.indexAt(clock.time));
        const at = rows.findIndex((row) => row.car === ui.car);
        dispatch({ type: 'car', car: rows[(at + by + rows.length) % rows.length].car });
      };
      switch (key) {
        case 'd':
          return () =>
            dispatch({
              type: 'beside',
              id: ui.beside ? null : DIRECTION_IDS[(DIRECTION_IDS.indexOf(ui.direction) + 1) % 4],
            });
        case 'f':
          return () => onBare(!ui.bare);
        case 'j':
          return move(1);
        case 'k':
          return move(-1);
        case 'r':
          return () => {
            if (ui.attempt) clock.playSequence(sequenceOf(ui.attempt, race.duration));
          };
        default:
          return null;
      }
    };
    const down = (event: KeyboardEvent) => {
      if (event.key === 'Tab') byPointer = false;
      if (event.defaultPrevented || event.ctrlKey || event.altKey || event.metaKey) return;
      const target = event.target instanceof Element ? event.target : null;
      if (event.key === 'Escape' && ui.bare) return onBare(false);
      // A list that has the focus uses the letters to find an option.
      const own = target?.matches('select, textarea, input:not([type=range]):not([type=checkbox])');
      const command = letters && !own ? lab(event) : null;
      if (command) {
        event.preventDefault();
        command();
        return;
      }
      // A table that scrolls keeps the arrows and the keys of its ends.
      if (target?.matches('[role=region][tabindex]') && /^(Arrow|Home|End)/.test(event.key)) return;
      const playback = commandFor(event, target, byPointer);
      if (!playback) return;
      event.preventDefault();
      playback(clock);
    };
    const up = (event: KeyboardEvent) => {
      const target = event.target instanceof Element ? event.target : null;
      if (event.key === ' ' && commandFor(event, target, byPointer)) event.preventDefault();
    };
    window.addEventListener('pointerdown', pointer, true);
    window.addEventListener('keydown', down);
    window.addEventListener('keyup', up);
    return () => {
      window.removeEventListener('pointerdown', pointer, true);
      window.removeEventListener('keydown', down);
      window.removeEventListener('keyup', up);
    };
  }, [race, clock, ui, dispatch, letters, onBare, onScreen]);
}
