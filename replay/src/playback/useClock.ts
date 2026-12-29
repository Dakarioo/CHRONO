import { useCallback, useEffect, useSyncExternalStore } from 'react';
import type { PositionStore } from '../data/positions';
import type { Clock } from './clock';

/**
 * Value that depends on the clock. The component is only rendered when the value changes, not at
 * each image: `read` must return a number, a text or a boolean.
 */
export function useClock<T extends number | string | boolean | null>(
  clock: Clock,
  read: (clock: Clock) => T,
): T {
  return useSyncExternalStore(clock.subscribe, () => read(clock));
}

/** Time rounded down to a multiple of `step` seconds. */
export function useTime(clock: Clock, step: number): number {
  return useClock(
    clock,
    useCallback((c: Clock) => Math.floor(c.time / step + 1e-6) * step, [step]),
  );
}

/**
 * Moves the clock with the images of the browser, keeps the positions around it in memory, and holds
 * it while they are missing. `onError` receives the failure of a slice, then `null` once one is read.
 */
export function usePlayback(
  clock: Clock,
  positions: PositionStore,
  onError: (error: unknown) => void,
): void {
  useEffect(() => {
    let frame = 0;
    let stopped = false;
    const wanted = new Set<number>();
    const need = (index: number) => {
      if (index < 0 || index >= positions.count || wanted.has(index)) return;
      wanted.add(index);
      positions
        .load(index)
        .then(
          () => {
            if (stopped) return;
            onError(null);
            if (positions.peek(clock.time)) clock.hold(false);
          },
          (error) => {
            if (stopped) return;
            clock.pause();
            onError(error);
          },
        )
        .finally(() => wanted.delete(index));
    };
    const supply = () => {
      const index = positions.indexAt(clock.time);
      if (!positions.peek(clock.time)) {
        clock.hold(true);
        need(index);
      } else {
        clock.hold(false);
        need(index + 1);
        if (clock.rate > 2) need(index + 2);
      }
    };
    const loop = (now: number) => {
      clock.tick(now);
      frame = requestAnimationFrame(loop);
    };
    // A hidden page gets no images: the race waits instead of jumping ahead when it is shown again.
    const visibility = () => {
      cancelAnimationFrame(frame);
      clock.hold(true);
      if (document.hidden) return;
      // The clock learns what time it is before going on, or it would catch up with the absence.
      clock.tick(performance.now());
      supply();
      frame = requestAnimationFrame(loop);
    };
    let last = -1;
    const unsubscribe = clock.subscribe(() => {
      const index = positions.indexAt(clock.time);
      if (index !== last || !positions.peek(clock.time)) {
        last = index;
        supply();
      }
    });
    supply();
    frame = requestAnimationFrame(loop);
    document.addEventListener('visibilitychange', visibility);
    return () => {
      stopped = true;
      cancelAnimationFrame(frame);
      unsubscribe();
      document.removeEventListener('visibilitychange', visibility);
    };
  }, [clock, positions, onError]);
}
