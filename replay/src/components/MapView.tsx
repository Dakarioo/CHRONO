import { type PointerEvent, type RefObject, useCallback, useEffect, useRef, useState } from 'react';
import type { Dispatch, Ui } from '../app/state';
import type { Race } from '../data/race';
import type { Clock } from '../playback/clock';
import { useClock } from '../playback/useClock';
import { type Layers, MapRenderer } from '../rendering/renderer';
import { COLOURS } from '../rendering/theme';

const LAYERS: readonly [keyof Layers, string][] = [
  ['corners', 'Virages'],
  ['sectors', 'Secteurs'],
  ['grid', 'Grille'],
  ['axis', 'Axe'],
];
/** Movement of the pointer, in pixels, from which a click becomes a drag. */
const DRAG_PX = 5;

interface Props {
  race: Race;
  clock: Clock;
  ui: Ui;
  dispatch: Dispatch;
  colours: Map<string, string>;
  renderer: RefObject<MapRenderer | null>;
}

export function MapView({ race, clock, ui, dispatch, colours, renderer }: Props) {
  const box = useRef<HTMLDivElement>(null);
  const track = useRef<HTMLCanvasElement>(null);
  const cars = useRef<HTMLCanvasElement>(null);
  const pointers = useRef(new Map<number, { x: number; y: number }>());
  const moved = useRef(false);
  const [dragging, setDragging] = useState(false);

  useEffect(() => {
    if (!box.current || !track.current || !cars.current) return undefined;
    const map = new MapRenderer(race, track.current, cars.current);
    renderer.current = map;
    const observer = new ResizeObserver(([entry]) => {
      const { width, height } = entry.contentRect;
      map.resize(width, height, window.devicePixelRatio || 1);
    });
    observer.observe(box.current);
    const unsubscribe = clock.subscribe(() => map.draw(clock.time));
    // The race may open at another time than its start.
    map.draw(clock.time);
    return () => {
      unsubscribe();
      observer.disconnect();
      map.destroy();
      renderer.current = null;
    };
  }, [race, clock, renderer]);

  const { selected, compared, follow, layers, watched } = ui;
  useEffect(() => {
    const rank = (id: string) => race.ranks.get(id) ?? -1;
    renderer.current?.setView({
      selected,
      compared,
      follow,
      layers,
      pair: watched ? [rank(watched.attacker), rank(watched.target)] : null,
    });
  }, [race, renderer, selected, compared, follow, layers, watched]);

  // React listens to the wheel passively: the page would scroll as well.
  useEffect(() => {
    const element = box.current;
    const wheel = (event: WheelEvent) => {
      event.preventDefault();
      const { left, top } = (event.currentTarget as HTMLElement).getBoundingClientRect();
      const factor = Math.exp(-event.deltaY * (event.deltaMode === 1 ? 0.05 : 0.0015));
      renderer.current?.zoom(factor, event.clientX - left, event.clientY - top);
    };
    element?.addEventListener('wheel', wheel, { passive: false });
    return () => element?.removeEventListener('wheel', wheel);
  }, [renderer]);

  const place = (event: PointerEvent) => {
    const { left, top } = event.currentTarget.getBoundingClientRect();
    return { x: event.clientX - left, y: event.clientY - top };
  };
  const down = (event: PointerEvent) => {
    event.currentTarget.setPointerCapture(event.pointerId);
    if (!pointers.current.size) moved.current = false;
    pointers.current.set(event.pointerId, place(event));
  };
  const move = (event: PointerEvent) => {
    const before = pointers.current.get(event.pointerId);
    const map = renderer.current;
    if (!before || !map) return;
    const now = place(event);
    if (!moved.current && Math.hypot(now.x - before.x, now.y - before.y) < DRAG_PX) return;
    if (!moved.current) {
      moved.current = true;
      setDragging(true);
      // The user takes the camera back.
      if (ui.follow && pointers.current.size === 1) dispatch({ type: 'follow', on: false });
    }
    const [other] = [...pointers.current].filter(([id]) => id !== event.pointerId);
    if (other) {
      // Two fingers: the distance between them gives the zoom.
      const [, still] = other;
      const factor =
        Math.hypot(now.x - still.x, now.y - still.y) /
        Math.max(1, Math.hypot(before.x - still.x, before.y - still.y));
      map.zoom(factor, (now.x + still.x) / 2, (now.y + still.y) / 2);
    } else {
      map.pan(now.x - before.x, now.y - before.y);
    }
    pointers.current.set(event.pointerId, now);
  };
  const up = (event: PointerEvent) => {
    if (!pointers.current.delete(event.pointerId)) return;
    if (pointers.current.size) return;
    setDragging(false);
    if (moved.current || event.type === 'pointercancel') return;
    const { x, y } = place(event);
    const car = renderer.current?.carAt(x, y) ?? null;
    if (car !== null) dispatch({ type: 'select', car });
  };

  const recorded = useClock(
    clock,
    useCallback((c: Clock) => {
      const place = c.time / c.sampling;
      return Math.abs(place - Math.round(place)) < 1e-4 || c.time === c.duration;
    }, []),
  );
  const held = useClock(
    clock,
    useCallback((c: Clock) => c.held, []),
  );
  const models = [...new Map(race.manifest.cars.map((car) => [car.vehicle.id, car.vehicle.name]))];

  return (
    <section className="map" aria-label="Carte du circuit">
      <div
        ref={box}
        className={dragging ? 'canvases dragging' : 'canvases'}
        onPointerDown={down}
        onPointerMove={move}
        onPointerUp={up}
        onPointerCancel={up}
      >
        <canvas ref={track} />
        <canvas
          ref={cars}
          role="img"
          data-testid="cars"
          aria-label={`Circuit ${race.track.name} vu de dessus. Le classement donne la place de chaque voiture.`}
        />
      </div>
      <div className="map-tools">
        <button type="button" onClick={() => renderer.current?.zoom(1.5)} aria-label="Zoomer">
          +
        </button>
        <button type="button" onClick={() => renderer.current?.zoom(1 / 1.5)} aria-label="Dézoomer">
          −
        </button>
        <button
          type="button"
          onClick={() => {
            dispatch({ type: 'follow', on: false });
            renderer.current?.showAll();
          }}
        >
          Vue générale
        </button>
        <button
          type="button"
          aria-pressed={follow}
          disabled={selected === null && !watched}
          onClick={() => dispatch({ type: 'follow', on: !follow })}
        >
          {follow ? 'Arrêter le suivi' : 'Suivre la voiture'}
        </button>
        <details>
          <summary>Calques</summary>
          <div className="menu">
            {LAYERS.map(([layer, label]) => (
              <label key={layer}>
                <input
                  type="checkbox"
                  checked={layers[layer]}
                  onChange={() => dispatch({ type: 'layer', layer })}
                />
                {label}
              </label>
            ))}
          </div>
        </details>
      </div>
      <footer>
        <ul className="legend" aria-label="Légende de la carte">
          {models.map(([id, name]) => (
            <li key={id}>
              <span className="swatch" style={{ background: colours.get(id) }} aria-hidden="true" />
              {name}
            </li>
          ))}
          <li>
            <span className="ring" style={{ borderColor: COLOURS.attack }} aria-hidden="true" />
            Attaque
          </li>
          <li>
            <span aria-hidden="true">×</span> Abandon, dernière place
          </li>
        </ul>
        <p className="precision" data-testid="precision">
          {recorded
            ? 'Positions relevées par le moteur'
            : 'Entre deux relevés : positions interpolées'}
        </p>
      </footer>
      {held && (
        <p className="waiting" role="status">
          Chargement des positions…
        </p>
      )}
    </section>
  );
}
