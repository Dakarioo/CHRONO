import { type PointerEvent, useEffect, useMemo, useRef } from 'react';
import { type Painter, Plotter, type View } from './plotter';
import type { StageProps } from './stage';
import { readTokens } from './tokens';
import { headingOf } from './trajectories';

interface Props extends StageProps {
  painter: Painter;
  /** Whether the map shows the attempt, with its two cars, or the race. */
  duel?: boolean;
}

/** Map of a direction: same places, same clock, its own painter. */
export function CircuitMap({ race, clock, ui, dispatch, painter, duel = false }: Props) {
  const box = useRef<HTMLDivElement>(null);
  const track = useRef<HTMLCanvasElement>(null);
  const cars = useRef<HTMLCanvasElement>(null);
  const plotter = useRef<Plotter | null>(null);

  useEffect(() => {
    if (!box.current || !track.current || !cars.current) return undefined;
    const root = box.current;
    const map = new Plotter(race, painter, readTokens(root), track.current, cars.current);
    plotter.current = map;
    const observer = new ResizeObserver(([entry]) => {
      const { width, height } = entry.contentRect;
      map.resize(width, height, window.devicePixelRatio || 1);
    });
    observer.observe(root);
    const unsubscribe = clock.subscribe(() => map.draw(clock.time));
    map.draw(clock.time);
    let gone = false;
    // A canvas does not draw itself again when a font arrives.
    document.fonts?.ready.then(() => {
      if (!gone) map.setTokens(readTokens(root));
    });
    return () => {
      gone = true;
      unsubscribe();
      observer.disconnect();
      map.destroy();
      plotter.current = null;
    };
  }, [race, clock, painter]);

  const { car, attempt, follow, near } = ui;
  const view = useMemo<View>(() => {
    const rank = (id: string) => race.ranks.get(id) ?? 0;
    if (duel && attempt) {
      const pair = [rank(attempt.attacker), rank(attempt.target)] as const;
      const turn = headingOf(race, attempt);
      return { selected: null, pair, follow: near ? pair : null, turn };
    }
    return { selected: car, pair: null, follow: follow ? [car] : null, turn: 0 };
  }, [race, duel, attempt, near, car, follow]);
  useEffect(() => plotter.current?.setView(view), [view]);

  const choose = (event: PointerEvent) => {
    const { left, top } = event.currentTarget.getBoundingClientRect();
    const found = plotter.current?.carAt(event.clientX - left, event.clientY - top) ?? null;
    if (found !== null) dispatch({ type: 'car', car: found });
  };
  return (
    <div ref={box} className="circuit" onPointerUp={choose}>
      <canvas ref={track} />
      <canvas
        ref={cars}
        role="img"
        data-testid="lab-cars"
        aria-label={`Circuit ${race.track.name} vu de dessus, ${race.starters.length} voitures. Le classement donne la place de chacune.`}
      />
    </div>
  );
}
