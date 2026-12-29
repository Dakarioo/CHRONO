/** Scales of the two figures of an attempt: the road laid flat, and the gap. In pixels. */

import { useEffect, useRef, useState } from 'react';
import type { Duel, Path } from './trajectories';

export interface Room {
  width: number;
  height: number;
}

/** Size of an element, to draw in pixels: the texts then keep their size at any width. */
export function useSize<T extends Element>() {
  const ref = useRef<T>(null);
  const [size, setSize] = useState<Room>({ width: 0, height: 0 });
  useEffect(() => {
    if (!ref.current) return undefined;
    const observer = new ResizeObserver(([entry]) => {
      const { width, height } = entry.contentRect;
      setSize({ width: Math.round(width), height: Math.round(height) });
    });
    observer.observe(ref.current);
    return () => observer.disconnect();
  }, []);
  return [ref, size] as const;
}

/** Whether a label centred on `x` is whole in a figure: cut in half, it would be another number. */
export const holds = (x: number, width: number, half = 24): boolean =>
  x >= half && x <= width - half;

export interface Pads {
  top: number;
  right: number;
  bottom: number;
  left: number;
}

const line = (xs: readonly number[], ys: readonly number[]): string =>
  xs.map((x, k) => `${k ? 'L' : 'M'}${x.toFixed(1)} ${ys[k].toFixed(1)}`).join('');

/**
 * Road laid flat: the distance along the axis goes to the right, the distance to the axis upwards.
 * The width is magnified, or two cars side by side could not be told apart. `magnified` says by how
 * much, so that the figure can say it too.
 */
export function stripOf(duel: Duel, { width, height }: Room, pads: Pads) {
  const { road } = duel;
  const [first, last] = [road.place[0], road.place[road.place.length - 1]];
  const reach = Math.max(...road.left, ...road.right.map((value) => -value));
  const sx = (width - pads.left - pads.right) / (last - first);
  const sy = (height - pads.top - pads.bottom) / (2 * reach);
  const x = (place: number) => pads.left + (place - first) * sx;
  const y = (aside: number) => pads.top + (reach - aside) * sy;
  const path = (car: Path) => line(car.place.map(x), car.aside.map(y));
  const edge = (side: readonly number[]) => line(road.place.map(x), side.map(y));
  const left = edge(road.left);
  const back = line([...road.place].reverse().map(x), [...road.right].reverse().map(y));
  return {
    x,
    y,
    first,
    last,
    reach,
    magnified: sy / sx,
    attacker: path(duel.attacker),
    target: path(duel.target),
    left,
    right: edge(road.right),
    surface: `${left}L${back.slice(1)}Z`,
    axis: `M${x(first)} ${y(0)}H${x(last)}`,
  };
}

/** Round step that gives about `count` graduations. */
export function stepFor(range: number, count: number): number {
  const rough = range / count;
  const power = 10 ** Math.floor(Math.log10(rough));
  return ([1, 2, 5].find((step) => step * power >= rough) ?? 10) * power;
}

export const ticks = (from: number, to: number, step: number): number[] => {
  const found = [];
  for (let k = Math.ceil(from / step - 1e-9); k * step <= to + 1e-9; k++) {
    // Without this sum, the graduation of zero would be written « -0 ».
    found.push(k * step + 0);
  }
  return found;
};

export function gapOf(duel: Duel, { width, height }: Room, pads: Pads) {
  const { time, metres } = duel.gap;
  const [low, high] = [Math.min(0, ...metres), Math.max(0, ...metres)];
  const room = 0.08 * (high - low || 1);
  const x = (at: number) =>
    pads.left + ((at - duel.from) / (duel.to - duel.from)) * (width - pads.left - pads.right);
  const y = (gap: number) =>
    pads.top + ((high + room - gap) / (high - low + 2 * room)) * (height - pads.top - pads.bottom);
  return { x, y, low, high, path: line(time.map(x), metres.map(y)) };
}
