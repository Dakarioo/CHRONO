import { useCallback, useEffect, useMemo, useState } from 'react';
import type { Series } from '../data/positions';
import type { Race } from '../data/race';
import { fixed } from '../data/text';
import type { Clock } from '../playback/clock';
import { useTime } from '../playback/useClock';
import { COLOURS } from '../rendering/theme';
import { Chart, type Line } from './Chart';
import { EventStrip } from './EventStrip';
import { StateStrip } from './StateStrip';
import { align } from './series';

const WINDOWS = { race: 'Course', lap: 'Tour', near: '30 s' } as const;
type Window = keyof typeof WINDOWS;
const NEAR_S = 15;

const one = (value: number) => fixed(value, 1);
const whole = (value: number) => fixed(value, 0);
const milli = (value: number) => fixed(value, 3);

/** Records of a car over the whole race, once they are read. */
function useSeries(race: Race, car: number | null): { series: Series | null; error: string } {
  const [found, setFound] = useState<{ car: number; series: Series } | null>(null);
  const [error, setError] = useState('');
  useEffect(() => {
    let current = true;
    setError('');
    if (car !== null) {
      race.positions.series(car).then(
        (series) => current && setFound({ car, series }),
        (reason) => current && setError(String(reason?.message ?? reason)),
      );
    }
    return () => {
      current = false;
    };
  }, [race, car]);
  return { series: found?.car === car ? found.series : null, error };
}

interface Props {
  race: Race;
  clock: Clock;
  selected: number;
  compared: number | null;
}

export function TelemetryPanel({ race, clock, selected, compared }: Props) {
  const [window, setWindow] = useState<Window>('lap');
  const first = useSeries(race, selected);
  const second = useSeries(race, compared);
  const time = useTime(clock, window === 'near' ? 0.2 : 1);

  const range = useMemo((): [number, number] => {
    if (window === 'near') return [time - NEAR_S, time + NEAR_S];
    if (window === 'lap') {
      const ends = race.laps[selected].laps.map((lap) => lap.end_s);
      const next = ends.findIndex((end) => end > time);
      const lap = next < 0 ? ends.length : next;
      const last = race.starters[selected].last_s ?? race.duration;
      // Once its race is over, the last lap of the car stays shown.
      const shown = lap === ends.length && last <= (ends.at(-1) ?? 0) + 0.1 ? lap - 1 : lap;
      return [ends[shown - 1] ?? 0, ends[shown] ?? last];
    }
    return [0, race.duration];
  }, [window, time, race, selected]);

  const lines = useMemo((): Line[] => {
    const label = (car: number) => `n° ${race.starters[car].number}`;
    const own = { label: label(selected), colour: COLOURS.selected };
    return compared === null || !second.series
      ? [own]
      : [own, { label: label(compared), colour: COLOURS.compared }];
  }, [race, selected, compared, second.series]);

  const data = useMemo(() => {
    const [a, b] = [first.series, second.series];
    if (!a) return null;
    const pair = (read: (series: Series) => Float64Array) =>
      align({ time: a.time, values: read(a) }, b && { time: b.time, values: read(b) });
    const { times } = race.history;
    return {
      speed: pair((series) => series.speed.map((value) => value * 3.6)),
      acceleration: pair((series) => series.acceleration),
      position: pair((series) => series.position),
      gap: align(
        { time: times, values: race.history.gaps(selected) },
        b && compared !== null ? { time: times, values: race.history.gaps(compared) } : null,
      ),
      states: b
        ? [
            { line: lines[0], car: selected, series: a },
            { line: lines[1], car: compared ?? selected, series: b },
          ]
        : [{ line: lines[0], car: selected, series: a }],
    };
  }, [race, first.series, second.series, selected, compared, lines]);

  const choose = useCallback((name: Window) => setWindow(name), []);
  const error = first.error || second.error;
  const shared = { lines, clock, range };
  return (
    <section className="telemetry" aria-labelledby="telemetry-title">
      <header>
        <h3 id="telemetry-title">Télémétrie</h3>
        <fieldset className="segmented">
          <legend className="hidden">Durée affichée</legend>
          {(Object.keys(WINDOWS) as Window[]).map((name) => (
            <button
              key={name}
              type="button"
              aria-pressed={window === name}
              onClick={() => choose(name)}
            >
              {WINDOWS[name]}
            </button>
          ))}
        </fieldset>
      </header>
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      {!data && !error && <p className="note">Lecture des relevés…</p>}
      {data && (
        <>
          <Chart title="Vitesse" unit="km/h" data={data.speed} format={one} {...shared} />
          <Chart
            title="Accélération longitudinale"
            unit="m/s²"
            data={data.acceleration}
            format={one}
            {...shared}
          />
          <StateStrip states={race.manifest.states} cars={data.states} range={range} />
          <EventStrip race={race} clock={clock} cars={data.states} range={range} />
          <Chart
            title="Position dans la course"
            unit=""
            data={data.position}
            format={whole}
            stepped
            inverted
            {...shared}
          />
          <Chart title="Écart au leader" unit="s" data={data.gap} format={milli} {...shared} />
          <p className="note">
            Relevés du moteur, sans lissage. Un clic sur un graphique déplace la lecture.
          </p>
        </>
      )}
    </section>
  );
}
