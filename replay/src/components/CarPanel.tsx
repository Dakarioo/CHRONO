import { useCallback, useEffect, useMemo, useState } from 'react';
import type { Dispatch, Ui } from '../app/state';
import type { Lap } from '../data/format';
import { rowAt, type Slice } from '../data/positions';
import type { Race } from '../data/race';
import {
  clockTime,
  fixed,
  gapText,
  lapTime,
  MISTAKE,
  STATE,
  STATUS,
  speed,
  word,
} from '../data/text';
import { tell, whereabouts } from '../events/describe';
import type { Clock } from '../playback/clock';
import { useClock } from '../playback/useClock';
import { TelemetryPanel } from '../telemetry/TelemetryPanel';
import { CarBadge } from './CarBadge';
import { WideTable } from './WideTable';

interface Props {
  race: Race;
  clock: Clock;
  ui: Ui;
  dispatch: Dispatch;
  colours: Map<string, string>;
  onCentre: (car: number) => void;
}

export function CarPanel({ race, clock, ui, dispatch, colours, onCentre }: Props) {
  const { selected, compared } = ui;
  const options = race.starters.map((car, rank) => (
    <option key={car.id} value={rank}>
      n° {car.number}, {car.driver.name}, {car.vehicle.name}
    </option>
  ));
  const read = (value: string) => (value === '' ? null : Number(value));
  return (
    <div className="car">
      <div className="pickers">
        <label>
          Voiture
          <select
            value={selected ?? ''}
            onChange={(event) => dispatch({ type: 'select', car: read(event.target.value) })}
          >
            <option value="">Aucune</option>
            {options}
          </select>
        </label>
        <label>
          Comparer à
          <select
            value={compared ?? ''}
            disabled={selected === null}
            onChange={(event) => dispatch({ type: 'compare', car: read(event.target.value) })}
          >
            <option value="">Aucune</option>
            {options.filter((_, rank) => rank !== selected)}
          </select>
        </label>
      </div>
      {selected === null ? (
        <p className="empty">
          Choisissez une voiture dans la liste, dans le classement ou sur la carte.
        </p>
      ) : (
        <>
          <Now
            race={race}
            clock={clock}
            car={selected}
            colour={colours.get(race.starters[selected].vehicle.id) ?? ''}
          />
          <div className="buttons">
            <button
              type="button"
              aria-pressed={ui.follow}
              onClick={() => dispatch({ type: 'follow', on: !ui.follow })}
            >
              {ui.follow ? 'Arrêter le suivi' : 'Suivre'}
            </button>
            <button type="button" onClick={() => onCentre(selected)}>
              Centrer la carte
            </button>
          </div>
          <TelemetryPanel race={race} clock={clock} selected={selected} compared={compared} />
          <Laps race={race} clock={clock} car={selected} other={compared} />
          <Recent race={race} clock={clock} car={selected} dispatch={dispatch} />
        </>
      )}
    </div>
  );
}

/** Slice that holds the time of the playback, or the last records of a car that is gone. */
function useSlice(race: Race, time: number): Slice | null {
  const { positions } = race;
  const index = positions.indexAt(time);
  const [loaded, setLoaded] = useState<Slice | null>(null);
  useEffect(() => {
    let current = true;
    positions.load(index).then(
      (slice) => current && setLoaded(slice),
      () => undefined, // The playback reports the failures of the slices that it needs.
    );
    return () => {
      current = false;
    };
  }, [positions, index]);
  return positions.peek(time) ?? (loaded?.index === index ? loaded : null);
}

/** Last record of the car: the values of the engine, never those of the interpolation. */
function Now({
  race,
  clock,
  car,
  colour,
}: {
  race: Race;
  clock: Clock;
  car: number;
  colour: string;
}) {
  const { history, starters, manifest, result } = race;
  const { id, number, driver, vehicle, last_s, grid } = starters[car];
  const last = last_s ?? 0;
  // Four times per second is as much as can be read.
  const time = useClock(
    clock,
    useCallback((c: Clock) => (c.playing ? Math.floor(c.time * 4) / 4 : c.time), []),
  );
  const over = time > last;
  const at = Math.min(time, last + 1e-4);
  const slice = useSlice(race, at);
  const row = slice ? rowAt(slice, car, at) : -1;
  const standing = history.of(car, history.indexAt(time));
  const final = result.classification.find((line) => line.car === id);
  const facts: [string, string][] = [
    ['Position', `${standing.position}${standing.position === 1 ? 're' : 'e'}`],
    ['Tour', slice && row >= 0 ? `${slice.lap(row)} sur ${manifest.race.laps}` : '–'],
    ['Vitesse', slice && row >= 0 ? speed(slice.speed(row)) : '–'],
    ['Accélération', slice && row >= 0 ? `${fixed(slice.acceleration(row), 1)} m/s²` : '–'],
    ['Écart au leader', gapText(standing.position, standing.lapsDown, standing.gapLeader)],
    ['État', slice && row >= 0 ? word(STATE, manifest.states[slice.state(row)]) : '–'],
  ];
  return (
    <section className="now" aria-label={`Voiture n° ${number}`} data-testid="car-now">
      <h2>
        <CarBadge car={starters[car]} colour={colour} /> {driver.name}
        <small>
          {vehicle.name}, {grid}
          {grid === 1 ? 're' : 'e'} sur la grille
        </small>
      </h2>
      <dl>
        {facts.map(([label, value]) => (
          <div key={label}>
            <dt>{label}</dt>
            <dd>{value}</dd>
          </div>
        ))}
      </dl>
      <p className="note">
        {row >= 0 && slice ? `Relevé du moteur à ${fixed(slice.time(row), 1)} s.` : ''}
        {over && final && (
          <>
            {' '}
            <strong>
              {word(STATUS, final.status)}
              {final.position !== null && `, ${final.position}${final.position === 1 ? 're' : 'e'}`}
              {final.total_time_s !== null && ` en ${lapTime(final.total_time_s)}`}
            </strong>
            . Le moteur retire de la piste une voiture qui a fini ou abandonné : voici ses dernières
            données.
          </>
        )}
      </p>
    </section>
  );
}

/** Laps completed so far, beside those of the other car. */
function Laps({
  race,
  clock,
  car,
  other,
}: {
  race: Race;
  clock: Clock;
  car: number;
  other: number | null;
}) {
  const done = (rank: number, time: number) =>
    race.laps[rank].laps.filter((lap) => lap.end_s <= time + 1e-9).length;
  const count = useClock(clock, (c) => done(car, c.time));
  const otherCount = useClock(clock, (c) => (other === null ? 0 : done(other, c.time)));
  const own = race.laps[car].laps.slice(0, count);
  const theirs = other === null ? [] : race.laps[other].laps.slice(0, otherCount);
  const sectors = race.track.sectors.length;
  const best = Math.min(...own.map((lap) => lap.lap_time_s));
  const mistakes = (lap: Lap) =>
    lap.errors.map(
      (error) => `${word(MISTAKE, error.kind)}, ${whereabouts(race, error.distance_m)}`,
    );
  return (
    <section className="laps" aria-labelledby="laps-title">
      <h3 id="laps-title">Tours terminés</h3>
      {own.length === 0 ? (
        <p className="note">Aucun tour terminé à cet instant.</p>
      ) : (
        <WideTable label="Tableau des tours">
          <table>
            <thead>
              <tr>
                <th scope="col">Tour</th>
                <th scope="col" className="right">
                  Temps
                </th>
                {other === null ? (
                  Array.from({ length: sectors }, (_, rank) => (
                    // biome-ignore lint/suspicious/noArrayIndexKey: the sectors never change.
                    <th key={rank} scope="col" className="right">
                      S{rank + 1}
                    </th>
                  ))
                ) : (
                  <>
                    <th scope="col" className="right">
                      n° {race.starters[other].number}
                    </th>
                    <th scope="col" className="right">
                      Différence
                    </th>
                  </>
                )}
                <th scope="col">Erreurs de pilotage</th>
              </tr>
            </thead>
            <tbody>
              {own.map((lap, rank) => {
                const facing = theirs[rank];
                return (
                  <tr key={lap.lap}>
                    <td>{lap.lap}</td>
                    <td className="right">
                      {lap.lap_time_s === best ? (
                        <strong>{lapTime(lap.lap_time_s)}</strong>
                      ) : (
                        lapTime(lap.lap_time_s)
                      )}
                    </td>
                    {other === null ? (
                      Array.from({ length: sectors }, (_, k) => (
                        // biome-ignore lint/suspicious/noArrayIndexKey: the sectors never change.
                        <td key={k} className="right">
                          {fixed(lap.sectors_s[k] ?? Number.NaN, 3)}
                        </td>
                      ))
                    ) : (
                      <>
                        <td className="right">{lapTime(facing?.lap_time_s ?? null)}</td>
                        <td className="right">
                          {facing
                            ? `${facing.lap_time_s >= lap.lap_time_s ? '+' : '−'}${fixed(
                                Math.abs(facing.lap_time_s - lap.lap_time_s),
                                3,
                              )}`
                            : '–'}
                        </td>
                      </>
                    )}
                    <td>{mistakes(lap).join(' ; ')}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </WideTable>
      )}
      <p className="note">
        Le premier tour compte depuis le signal. Ses secteurs comptent depuis le passage sur la
        ligne.
        {other !== null && ' Différence : l’autre voiture moins celle-ci.'}
      </p>
    </section>
  );
}

/** Last events of the car, before the time of the playback. */
function Recent({
  race,
  clock,
  car,
  dispatch,
}: {
  race: Race;
  clock: Clock;
  car: number;
  dispatch: Dispatch;
}) {
  const { id } = race.starters[car];
  const own = useMemo(
    () => race.events.filter((event) => event.cars.includes(id) && event.type !== 'grid'),
    [race, id],
  );
  const count = useClock(clock, (c) => own.filter((event) => event.time_s <= c.time + 1e-9).length);
  return (
    <section aria-labelledby="recent-title">
      <h3 id="recent-title">Derniers événements</h3>
      {count === 0 && <p className="note">Aucun événement pour cette voiture à cet instant.</p>}
      <ul className="events">
        {own
          .slice(Math.max(0, count - 5), count)
          .reverse()
          .map((event) => (
            <li key={event.id}>
              <button type="button" onClick={() => clock.seek(event.time_s)}>
                <time>{clockTime(event.time_s)}</time>
                <span>{tell(race, event)}</span>
              </button>
            </li>
          ))}
      </ul>
      <button
        type="button"
        onClick={() => {
          dispatch({ type: 'eventCar', car: id });
          dispatch({ type: 'tab', tab: 'events' });
        }}
      >
        Tous ses événements ({own.length})
      </button>
    </section>
  );
}
