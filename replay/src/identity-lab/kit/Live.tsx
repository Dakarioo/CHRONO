import { useEffect, useRef } from 'react';
import type { Clock } from '../../playback/clock';
import { readTokens, type Tokens } from './tokens';

export interface LiveScene {
  context: CanvasRenderingContext2D;
  width: number;
  height: number;
  tokens: Tokens;
  time: number;
}

interface Props {
  clock: Clock;
  /** Must not change at each render: the drawing would start again. */
  paint: (scene: LiveScene) => void;
  className?: string;
  label: string;
}

/** A small canvas that is drawn again at each step of the clock, and when its size changes. */
export function Live({ clock, paint, className = '', label }: Props) {
  const canvas = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const element = canvas.current;
    const context = element?.getContext('2d');
    if (!element || !context) return undefined;
    let tokens = readTokens(element);
    let [width, height] = [0, 0];
    const draw = () => {
      if (!width || !height) return;
      const ratio = window.devicePixelRatio || 1;
      context.setTransform(ratio, 0, 0, ratio, 0, 0);
      context.clearRect(0, 0, width, height);
      paint({ context, width, height, tokens, time: clock.time });
    };
    const observer = new ResizeObserver(([entry]) => {
      ({ width, height } = entry.contentRect);
      const ratio = window.devicePixelRatio || 1;
      element.width = Math.round(width * ratio);
      element.height = Math.round(height * ratio);
      draw();
    });
    observer.observe(element);
    const unsubscribe = clock.subscribe(draw);
    let gone = false;
    document.fonts?.ready.then(() => {
      if (gone) return;
      tokens = readTokens(element);
      draw();
    });
    return () => {
      gone = true;
      observer.disconnect();
      unsubscribe();
    };
  }, [clock, paint]);
  return <canvas ref={canvas} className={`live ${className}`} role="img" aria-label={label} />;
}
