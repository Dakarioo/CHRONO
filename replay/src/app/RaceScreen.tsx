import { useCallback, useEffect, useMemo, useReducer, useRef, useState } from 'react';
import { CarPanel } from '../components/CarPanel';
import { Leaderboard } from '../components/Leaderboard';
import { MapView } from '../components/MapView';
import { Moments } from '../components/Moments';
import { Performance } from '../components/Performance';
import { Results } from '../components/Results';
import { Tabs } from '../components/Tabs';
import { Timeline } from '../components/Timeline';
import type { Race } from '../data/race';
import { laps } from '../data/text';
import { EventLog } from '../events/EventLog';
import { Overtakes, WatchBar } from '../events/Overtakes';
import { Clock } from '../playback/clock';
import { SHORTCUTS, useShortcuts } from '../playback/shortcuts';
import { usePlayback } from '../playback/useClock';
import type { MapRenderer } from '../rendering/renderer';
import { modelColours } from '../rendering/theme';
import { initialUi, reduce, type Tab } from './state';

const TABS: readonly (readonly [Tab, string])[] = [
  ['car', 'Voiture'],
  ['events', 'Événements'],
  ['overtakes', 'Dépassements'],
  ['moments', 'Moments'],
];

interface Props {
  race: Race;
  /** Time at which the race is shown first, in seconds. */
  start: number;
  measured: boolean;
  onLeave: () => void;
}

export function RaceScreen({ race, start, measured, onLeave }: Props) {
  const [clock] = useState(() => {
    const created = new Clock(race.duration, race.manifest.race.sampling_s);
    if (start) created.seek(start);
    return created;
  });
  const pole = race.starters.findIndex((car) => car.grid === 1);
  const [ui, dispatch] = useReducer(reduce, pole < 0 ? null : pole, initialUi);
  const [error, setError] = useState('');
  const renderer = useRef<MapRenderer | null>(null);
  const colours = useMemo(
    () => modelColours(race.manifest.cars.map((car) => car.vehicle.id)),
    [race],
  );
  usePlayback(
    clock,
    race.positions,
    useCallback((reason) => {
      setError(reason === null ? '' : String((reason as Error).message ?? reason));
    }, []),
  );
  useShortcuts(
    clock,
    useCallback(() => dispatch({ type: 'select', car: null }), []),
  );
  // Choosing another car ends the sequence: the race is no longer stopped at its end.
  useEffect(() => {
    if (!ui.watched && clock.sequence) clock.endSequence();
  }, [ui.watched, clock]);
  const centre = useCallback((car: number) => {
    dispatch({ type: 'follow', on: false });
    renderer.current?.centre(car);
  }, []);
  const { manifest, track } = race;
  const shared = { race, clock, ui, dispatch };
  return (
    <div className={ui.results ? 'race with-results' : 'race'}>
      <header className="top">
        <h1>
          {manifest.race.name || track.name}
          <small>
            {track.name}, {race.starters.length} voitures, {laps(manifest.race.laps)}
          </small>
        </h1>
        <p className="warning">Course simulée. Elle ne prédit aucune course réelle.</p>
        <nav>
          <details className="keys">
            <summary>Clavier</summary>
            <dl className="menu">
              {SHORTCUTS.map(([key, what]) => (
                <div key={key}>
                  <dt>{key}</dt>
                  <dd>{what}</dd>
                </div>
              ))}
            </dl>
          </details>
          <button
            type="button"
            aria-pressed={ui.results}
            onClick={() => dispatch({ type: 'results', on: !ui.results })}
          >
            Résultats
          </button>
          <button type="button" onClick={onLeave}>
            Changer de course
          </button>
        </nav>
      </header>
      {error && (
        <p className="error banner" role="alert">
          Lecture arrêtée. {error}
        </p>
      )}
      {ui.results && (
        <main className="panel">
          <Results race={race} clock={clock} dispatch={dispatch} colours={colours} />
        </main>
      )}
      {/* Kept on the page under the results: coming back finds the same view of the map. */}
      <main className="stage" hidden={ui.results}>
        <Leaderboard {...shared} colours={colours} />
        <div className="centre">
          <WatchBar {...shared} />
          <MapView {...shared} colours={colours} renderer={renderer} />
        </div>
        <aside className="panel side" aria-label="Détails">
          <Tabs
            label="Détails"
            tabs={TABS}
            current={ui.tab}
            onChange={(tab) => dispatch({ type: 'tab', tab })}
          >
            {ui.tab === 'car' && <CarPanel {...shared} colours={colours} onCentre={centre} />}
            {ui.tab === 'events' && <EventLog {...shared} />}
            {ui.tab === 'overtakes' && <Overtakes {...shared} />}
            {ui.tab === 'moments' && <Moments {...shared} colours={colours} />}
          </Tabs>
        </aside>
      </main>
      <Timeline {...shared} />
      {measured && <Performance race={race} renderer={renderer} />}
    </div>
  );
}
