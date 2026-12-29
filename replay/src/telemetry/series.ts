/** Preparation of the recorded series for the charts. Nothing is smoothed nor filled in. */

export type Values = (number | null)[];

/**
 * Two series on one axis of time. A car has no value at the instants of the other one: its line stops
 * where its race stopped.
 */
export function align(
  first: { time: ArrayLike<number>; values: ArrayLike<number> },
  second: { time: ArrayLike<number>; values: ArrayLike<number> } | null,
): [number[], ...Values[]] {
  const clean = (value: number) => (Number.isNaN(value) ? null : value);
  if (!second) return [Array.from(first.time), Array.from(first.values, clean)];
  const times: number[] = [];
  const [a, b]: [Values, Values] = [[], []];
  let [i, j] = [0, 0];
  while (i < first.time.length || j < second.time.length) {
    const now = Math.min(first.time[i] ?? Infinity, second.time[j] ?? Infinity);
    times.push(now);
    a.push(first.time[i] === now ? clean(first.values[i++]) : null);
    b.push(second.time[j] === now ? clean(second.values[j++]) : null);
  }
  return [times, a, b];
}

/** Rank of the last time at or before `time`, or -1. */
export function lastAt(times: ArrayLike<number>, time: number): number {
  let low = -1;
  let high = times.length - 1;
  while (low < high) {
    const middle = (low + high + 1) >> 1;
    if (times[middle] <= time + 1e-9) low = middle;
    else high = middle - 1;
  }
  return low;
}

export interface Run {
  state: number;
  from: number;
  to: number;
}

/** Periods during which a car kept the same state. */
export function runs(time: ArrayLike<number>, state: ArrayLike<number>): Run[] {
  const found: Run[] = [];
  for (let k = 0; k < time.length; k++) {
    const last = found.at(-1);
    if (last && last.state === state[k]) last.to = time[k];
    else {
      if (last) last.to = time[k];
      found.push({ state: state[k], from: time[k], to: time[k] });
    }
  }
  return found;
}
