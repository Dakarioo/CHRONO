import { type Dispatch, MOST_MOMENTS, type Ui } from '../app/state';
import type { Race } from '../data/race';
import { clockTime, gapText } from '../data/text';
import type { Clock } from '../playback/clock';
import { CarBadge } from './CarBadge';
import { Icon } from './icons';
import { WideTable } from './WideTable';

interface Props {
  race: Race;
  clock: Clock;
  ui: Ui;
  dispatch: Dispatch;
  colours: Map<string, string>;
}

/** Recorded classification at several times of the race, side by side. */
export function Moments({ race, clock, ui, dispatch, colours }: Props) {
  const { history, starters } = race;
  const records = ui.moments.map((time) => {
    const index = history.indexAt(time);
    return { time, index, standings: history.standings(index) };
  });
  const order = records.at(-1)?.standings.map((line) => line.car) ?? [];
  return (
    <section className="moments" aria-labelledby="moments-title">
      <h2 id="moments-title">Comparer des moments</h2>
      <p className="note">
        Gardez jusqu’à {MOST_MOMENTS} instants : leurs classements enregistrés s’affichent côte à
        côte.
      </p>
      <button type="button" onClick={() => dispatch({ type: 'addMoment', time: clock.time })}>
        Garder cet instant
      </button>
      {records.length > 0 && (
        <WideTable label="Tableau des moments">
          <table>
            <thead>
              <tr>
                <th scope="col">Voiture</th>
                {records.map(({ time }) => (
                  <th key={time} scope="col">
                    <button
                      type="button"
                      onClick={() => clock.seek(time)}
                      aria-label={`Aller à ${clockTime(time)}`}
                    >
                      {clockTime(time)}
                    </button>
                    <button
                      type="button"
                      className="bare"
                      onClick={() => dispatch({ type: 'removeMoment', time })}
                      aria-label={`Retirer l’instant ${clockTime(time)}`}
                    >
                      <Icon name="close" />
                    </button>
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {order.map((car) => (
                <tr key={car}>
                  <th scope="row">
                    <CarBadge
                      car={starters[car]}
                      colour={colours.get(starters[car].vehicle.id) ?? ''}
                    />
                  </th>
                  {records.map(({ time, index }, rank) => {
                    const line = history.of(car, index);
                    const before = rank ? history.of(car, records[rank - 1].index).position : null;
                    const gained = before === null ? 0 : before - line.position;
                    return (
                      <td key={time}>
                        <strong>{line.position}</strong>{' '}
                        <span className={gained > 0 ? 'up' : 'down'}>
                          {gained > 0 ? `▲${gained}` : gained < 0 ? `▼${-gained}` : ''}
                        </span>
                        <small>{gapText(line.position, line.lapsDown, line.gapLeader)}</small>
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </WideTable>
      )}
    </section>
  );
}
