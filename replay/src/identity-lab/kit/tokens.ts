/**
 * Design tokens, as the canvases read them.
 *
 * The values live in the style sheet of each direction, `tokens.css`. The canvases have no style
 * sheet: they read the same variables on the element of the direction. Changing a token there
 * changes the components, the charts and the map together.
 */

/** The names that every direction must define. The tests check it. */
export const TOKENS = [
  '--surface',
  '--surface-raised',
  '--surface-sunken',
  '--line',
  '--line-strong',
  '--text',
  '--text-muted',
  '--accent',
  '--on-accent',
  '--select',
  '--on-select',
  '--attack',
  '--on-attack',
  '--success',
  '--failure',
  '--error',
  '--focus',
  '--model-1',
  '--model-2',
  '--model-3',
  '--on-model',
  '--road',
  '--road-edge',
  '--chart-line',
  '--chart-second',
  '--chart-grid',
  '--chart-width',
  '--font-text',
  '--font-figure',
  '--font-display',
  '--weight-text',
  '--weight-strong',
  '--weight-figure',
  '--size-note',
  '--size-text',
  '--size-data',
  '--size-title',
  '--size-hero',
  '--space-1',
  '--space-2',
  '--space-3',
  '--space-4',
  '--space-5',
  '--border',
  '--border-strong',
  '--radius',
  '--shadow',
  '--icon-size',
  '--icon-stroke',
  '--target',
  '--motion-fast',
  '--motion-enter',
  '--motion-ease',
] as const;
export type Token = (typeof TOKENS)[number];
export type Tokens = Readonly<Record<Token, string>>;

export function readTokens(element: Element): Tokens {
  const style = getComputedStyle(element);
  return Object.fromEntries(
    TOKENS.map((name) => [name, style.getPropertyValue(name).trim()]),
  ) as Tokens;
}

/** Font of a canvas, from the tokens. */
export const fontOf = (
  tokens: Tokens,
  px: number,
  family: '--font-text' | '--font-figure' | '--font-display' = '--font-figure',
  weight: string | number = 600,
  style = '',
): string => `${style} ${weight} ${px}px ${tokens[family] || 'sans-serif'}`.trim();
