import { useEffect } from 'react';
import type { Clock } from './clock';

export const SHORTCUTS: readonly [string, string][] = [
  ['Espace', 'Lecture ou pause'],
  ['← →', 'Reculer ou avancer de 5 s'],
  ['Maj + ← →', 'Relevé précédent ou suivant (0,1 s)'],
  ['Début, Fin', 'Début ou fin de la course'],
  ['+ −', 'Vitesse de lecture'],
  ['Échap', 'Désélectionner la voiture'],
];

/** Fields that use the keys themselves: a text, a list. */
const OWN_KEYS =
  'input:not([type=range]):not([type=checkbox]):not([type=radio]), textarea, select, [contenteditable=""], [contenteditable=true], dialog *';
/** The tabs and the tables that scroll use the arrows, not the space bar. */
const OWN_ARROWS = '[role=tablist] *, .scroll-x[tabindex]';
const ACTIVABLE = 'button, a, summary, input, [role=button]';

/** What a key does, or `null` when it is not for the player. */
export function commandFor(
  event: Pick<KeyboardEvent, 'key' | 'shiftKey' | 'ctrlKey' | 'altKey' | 'metaKey'>,
  target: Element | null,
  byPointer: boolean,
): ((clock: Clock) => void) | null {
  if (event.ctrlKey || event.altKey || event.metaKey || target?.matches(OWN_KEYS)) return null;
  switch (event.key) {
    case ' ':
      // A button reached with the keyboard is activated by the space bar. After a click, the focus
      // stays on the button without the user meaning it: the space bar is then for the player.
      if (target?.matches(ACTIVABLE) && !byPointer) return null;
      return (clock) => clock.toggle();
    case '+':
      return (clock) => clock.changeRate(1);
    case '-':
      return (clock) => clock.changeRate(-1);
  }
  if (target?.matches(OWN_ARROWS)) return null;
  switch (event.key) {
    case 'ArrowLeft':
      return event.shiftKey ? (clock) => clock.step(-1) : (clock) => clock.skip(-5);
    case 'ArrowRight':
      return event.shiftKey ? (clock) => clock.step(1) : (clock) => clock.skip(5);
    case 'Home':
      return (clock) => clock.seek(0);
    case 'End':
      return (clock) => clock.seek(clock.duration);
    default:
      return null;
  }
}

export function useShortcuts(clock: Clock, onEscape: () => void): void {
  useEffect(() => {
    let byPointer = false;
    const pointer = () => {
      byPointer = true;
    };
    const key = (event: KeyboardEvent) => {
      if (event.key === 'Tab') byPointer = false;
      if (event.defaultPrevented) return;
      const target = event.target instanceof Element ? event.target : null;
      if (event.key === 'Escape' && !target?.matches(OWN_KEYS)) {
        onEscape();
        return;
      }
      const command = commandFor(event, target, byPointer);
      if (!command) return;
      event.preventDefault();
      command(clock);
    };
    // A button clicked by the space bar reacts when the key goes up.
    const up = (event: KeyboardEvent) => {
      const target = event.target instanceof Element ? event.target : null;
      if (event.key === ' ' && commandFor(event, target, byPointer)) event.preventDefault();
    };
    window.addEventListener('pointerdown', pointer, true);
    window.addEventListener('keydown', key);
    window.addEventListener('keyup', up);
    return () => {
      window.removeEventListener('pointerdown', pointer, true);
      window.removeEventListener('keydown', key);
      window.removeEventListener('keyup', up);
    };
  }, [clock, onEscape]);
}
