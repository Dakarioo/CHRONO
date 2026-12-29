import { useCallback, useMemo, useState } from 'react';
import type { Dispatch, Ui } from '../app/state';
import type { Race } from '../data/race';
import { clockTime, gapText, STATUS, word } from '../data/text';
import { tell } from '../events/describe';
import type { Clock } from '../playback/clock';
import { useClock } from '../playback/useClock';
import { CarBadge } from './CarBadge';

/** Time (s) during which a change of position stays marked. */
const RECENT_S = 5;

interface Props {
  race: Race;
  clock: Clock;
  ui: Ui;
  dispatch: Dispatch;
  colours: Map<string, string>;
}

/**
 * Classification of the last record at or before the time of the playback. Every value is read in
 * the history of the race: none is deduced from the positions drawn on the map.
 */
export function Leaderboard({ race, clock, ui, dispatch, colours }: Props) {
  const { history, starters, absent, events } = race;
  const [interval, setInterval] = useState(false);
  const index = useClock(
    clock,
    useCallback((c: Clock) => history.indexAt(c.time), [history]),
  );
  const time = history.times[index];
  const standings = useMemo(() => history.standings(index), [history, index]);
  const changes = useMemo(() => events.filter((e) => e.type === 'position_change'), [events]);
  const past = changes.filter((event) => event.time_s <= time);
  const latest = past.at(-1);
  const recent = new Map(
    past.filter((event) => event.time_s > time - RECENT_S).map((event) => [event.cars[0], event]),
  );
  return (
    <section className="panel leaderboard" aria-labelledby="leaderboard-title">
      <header>
        <h2 id="leaderboard-title">Classement</h2>
        <span className="note" data-testid="standing-time">
          relevé à {clockTime(time, 0)}
        </span>
        <label className="choice">
          <select
            aria-label="Écart affiché"
            value={interval ? 'ahead' : 'leader'}
            onChange={(event) => setInterval(event.target.value === 'ahead')}
          >
            <option value="leader">Écart au leader</option>
            <option value="ahead">Écart à la voiture de devant</option>
          </select>
        </label>
      </header>
      <div className="scroll">
        <table>
          <thead>
            <tr>
              <th scope="col">Pos.</th>
              <th scope="col" title="Places gagnées ou perdues depuis la grille">
                <abbr title="Places gagnées ou perdues depuis la grille">+/−</abbr>
              </th>
              <th scope="col">N°</th>
              <th scope="col">Pilote, véhicule</th>
              <th scope="col" className="right">
                Tours
              </th>
              <th scope="col" className="right">
                Écart
              </th>
              <th scope="col">Statut</th>
            </tr>
          </thead>
          <tbody>
            {standings.map((line) => {
              const car = starters[line.car];
              const gained = (car.grid ?? line.position) - line.position;
              const change = recent.get(car.id);
              const gap = interval && line.position > 1;
              return (
                <tr
                  key={car.id}
                  data-car={car.id}
                  className={[
                    line.car === ui.selected && 'selected',
                    line.car === ui.compared && 'compared',
                    line.status !== 'running' && 'over',
                    change && 'changed',
                  ]
                    .filter(Boolean)
                    .join(' ')}
                  onClick={() => dispatch({ type: 'select', car: line.car })}
                >
                  <td className="position">{line.position}</td>
                  <td
                    className={gained > 0 ? 'up' : gained < 0 ? 'down' : 'same'}
                    title={change ? tell(race, change) : undefined}
                  >
                    {gained > 0 ? `▲${gained}` : gained < 0 ? `▼${-gained}` : '='}
                  </td>
                  <td>
                    <button
                      type="button"
                      className="bare"
                      aria-pressed={line.car === ui.selected}
                      aria-label={`Sélectionner la voiture n° ${car.number}`}
                    >
                      <CarBadge car={car} colour={colours.get(car.vehicle.id) ?? ''} />
                    </button>
                  </td>
                  <td className="who">
                    {car.driver.name}
                    <small>{car.vehicle.name}</small>
                  </td>
                  <td className="right">{line.laps}</td>
                  <td className="right">
                    {gap
                      ? gapText(line.position, 0, line.gapAhead)
                      : gapText(line.position, line.lapsDown, line.gapLeader)}
                  </td>
                  <td>{word(STATUS, line.status)}</td>
                </tr>
              );
            })}
            {absent.map((car) => (
              <tr key={car.id} data-car={car.id} className="over">
                <td>–</td>
                <td />
                <td>
                  <CarBadge car={car} colour={colours.get(car.vehicle.id) ?? ''} />
                </td>
                <td className="who">
                  {car.driver.name}
                  <small>{car.vehicle.name}</small>
                </td>
                <td className="right">0</td>
                <td className="right">–</td>
                <td>{STATUS.not_started}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="note latest" data-testid="latest-change">
        {latest ? (
          <>
            Dernier changement, à {clockTime(latest.time_s)} : {tell(race, latest)}.
          </>
        ) : (
          'Aucun changement de place depuis le départ.'
        )}
        {standings.some((line) => line.status === 'finished') &&
          ' Classement provisoire du moteur : les écarts officiels sont dans les résultats.'}
      </p>
    </section>
  );
}
