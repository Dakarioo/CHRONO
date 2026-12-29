import { type RefObject, useEffect, useState } from 'react';
import type { Race } from '../data/race';
import type { MapRenderer } from '../rendering/renderer';

/** Measurements, shown with `?mesures` in the address. The benchmarks read them. */
export function Performance({
  race,
  renderer,
}: {
  race: Race;
  renderer: RefObject<MapRenderer | null>;
}) {
  const [text, setText] = useState('');
  useEffect(() => {
    const gaps: number[] = [];
    let last = performance.now();
    let frame = requestAnimationFrame(function count(now) {
      gaps.push(now - last);
      last = now;
      if (gaps.length > 240) gaps.shift();
      frame = requestAnimationFrame(count);
    });
    const timer = setInterval(() => {
      const quantile = (values: readonly number[], share: number) =>
        [...values].sort((a, b) => a - b)[Math.floor(share * (values.length - 1))] ?? 0;
      const costs = renderer.current?.costs ?? [];
      const [open] = performance.getEntriesByName('chrono:open', 'measure').slice(-1);
      setText(
        [
          `ouverture ${open?.duration.toFixed(0)} ms`,
          `dessin ${quantile(costs, 0.5).toFixed(2)} ms, 95 % sous ${quantile(costs, 0.95).toFixed(2)} ms`,
          `intervalle ${quantile(gaps, 0.5).toFixed(1)} ms, 99 % sous ${quantile(gaps, 0.99).toFixed(1)} ms`,
          `tranches ${race.positions.held} sur ${race.positions.count}`,
        ].join(' | '),
      );
    }, 500);
    return () => {
      cancelAnimationFrame(frame);
      clearInterval(timer);
    };
  }, [race, renderer]);
  return (
    <output className="performance" data-testid="performance">
      {text}
    </output>
  );
}
