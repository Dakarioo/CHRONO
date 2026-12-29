import { useEffect, useRef } from 'react';
import type { Series } from '../../data/positions';
import type { Clock } from '../../playback/clock';
import { lastAt } from '../../telemetry/series';
import { readTokens, type Tokens } from './tokens';

export interface TraceScene {
  context: CanvasRenderingContext2D;
  width: number;
  height: number;
  tokens: Tokens;
  series: Series;
  /** Ranks of the first and last records of the window. */
  first: number;
  last: number;
  from: number;
  now: number;
  /** Top of the scale of speeds, in metres per second: the same for every direction. */
  top: number;
  x: (time: number) => number;
}

interface Props {
  clock: Clock;
  series: Series | null;
  /** Seconds shown before the time of the clock. */
  span: number;
  paint: (scene: TraceScene) => void;
  label: string;
}

/** Top of the scale: the next multiple of 50 km/h above the highest recorded speed. */
export function topSpeed(series: Series): number {
  const highest = series.speed.reduce((a, b) => Math.max(a, b), 0) * 3.6;
  return (Math.ceil(highest / 50) * 50) / 3.6;
}

/** Last seconds of a recorded series. Nothing to come is shown, nothing is smoothed. */
export function Trace({ clock, series, span, paint, label }: Props) {
  const canvas = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const element = canvas.current;
    const context = element?.getContext('2d');
    if (!element || !context || !series) return undefined;
    const tokens = readTokens(element);
    const top = topSpeed(series);
    let size = { width: 0, height: 0 };
    let shown = '';
    const draw = () => {
      const { width, height } = size;
      if (!width) return;
      const now = clock.time;
      const last = lastAt(series.time, now);
      // The records change ten times per second: drawing more often would show nothing new.
      const key = `${last}/${width}/${height}`;
      if (key === shown) return;
      shown = key;
      const ratio = window.devicePixelRatio || 1;
      context.setTransform(ratio, 0, 0, ratio, 0, 0);
      context.clearRect(0, 0, width, height);
      const from = now - span;
      const first = Math.max(0, lastAt(series.time, from));
      const x = (time: number) => ((time - from) / span) * width;
      paint({ context, width, height, tokens, series, first, last, from, now, top, x });
    };
    const observer = new ResizeObserver(([entry]) => {
      size = { width: entry.contentRect.width, height: entry.contentRect.height };
      const ratio = window.devicePixelRatio || 1;
      element.width = Math.round(size.width * ratio);
      element.height = Math.round(size.height * ratio);
      shown = '';
      draw();
    });
    observer.observe(element);
    const unsubscribe = clock.subscribe(draw);
    return () => {
      observer.disconnect();
      unsubscribe();
    };
  }, [clock, series, span, paint]);
  return (
    <div className="trace">
      <canvas ref={canvas} role="img" aria-label={label} />
    </div>
  );
}
