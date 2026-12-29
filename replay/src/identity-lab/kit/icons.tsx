/** One vocabulary of signs, drawn by each direction in its own language. */

export const ICONS = [
  'play',
  'pause',
  'back',
  'forward',
  'replay',
  'loop',
  'slow',
  'previous',
  'next',
  'near',
  'far',
  'start',
  'overtake_attempt',
  'overtake',
  'overtake_failed',
  'best_lap',
  'off_track',
  'alert',
  'finish',
] as const;
export type IconName = (typeof ICONS)[number];
export type IconSet = Readonly<Record<IconName, string>>;

/** Sign of an event. What has no sign of its own is an alert, never nothing. */
export function iconOf(type: string): IconName {
  if (type === 'race_end') return 'finish';
  return (ICONS as readonly string[]).includes(type) ? (type as IconName) : 'alert';
}

/**
 * The shapes are filled or drawn as lines by the style sheet of the direction. The sign is always
 * beside a text or inside a named button: the screen readers do not need it.
 */
export function Icon({ set, name }: { set: IconSet; name: IconName }) {
  return (
    <svg className="icon" viewBox="0 0 24 24" aria-hidden="true" focusable="false">
      <path d={set[name]} />
    </svg>
  );
}
