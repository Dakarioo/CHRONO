import { useMemo } from 'react';
import type { RaceEvent } from '../data/format';
import type { Race } from '../data/race';
import { clockTime } from '../data/text';
import { tell } from '../events/describe';
import type { Clock } from '../playback/clock';
import { AXIS_PX, type Line, RIGHT_PX } from './Chart';

/** Each kind has its own shape: the colour only helps. Around the origin, 10 pixels wide. */
const MARKS = {
  passes: { label: 'Dépasse', colour: '#53c556', path: 'M0,-5 L5,4 L-5,4 Z' },
  passed: { label: 'Est dépassée', colour: '#f18a59', path: 'M0,5 L5,-4 L-5,-4 Z' },
  fails: { label: 'Tentative sans succès', colour: '#fbb315', path: 'M-4,-4 L4,4 M4,-4 L-4,4' },
  incident: { label: 'Incident', colour: '#ff8f8f', path: 'M-4,-4 H4 V4 H-4 Z' },
  lap: { label: 'Meilleur tour, arrivée', colour: '#ffffff', path: 'M0,-5 L5,0 L0,5 L-5,0 Z' },
} as const;
type Mark = keyof typeof MARKS;

/** What an event is for a car, or `null` when it is not one that explains its speed or its place. */
export function markOf({ type, cars }: RaceEvent, car: string): Mark | null {
  const own = cars[0] === car;
  if (type === 'overtake') return own ? 'passes' : cars.includes(car) ? 'passed' : null;
  if (type === 'contact') return cars.includes(car) ? 'incident' : null;
  if (!own) return null;
  if (type === 'overtake_failed') return 'fails';
  if (['off_track', 'safety', 'retirement'].includes(type)) return 'incident';
  return ['best_lap', 'finish'].includes(type) ? 'lap' : null;
}

interface Props {
  race: Race;
  clock: Clock;
  cars: readonly { line: Line; car: number }[];
  range: readonly [number, number];
}

/** Main events of each car, under the charts, on the same axis of time. */
export function EventStrip({ race, clock, cars, range: [from, to] }: Props) {
  const strips = useMemo(
    () =>
      cars.map(({ line, car }) => ({
        line,
        events: race.events.flatMap((event) => {
          const mark = markOf(event, race.starters[car].id);
          return mark ? [{ event, mark }] : [];
        }),
      })),
    [race, cars],
  );
  return (
    <figure className="chart strip" data-testid="main-events">
      <figcaption>
        <strong>Événements importants</strong>
      </figcaption>
      {strips.map(({ line, events }) => {
        const shown = events.filter(({ event }) => event.time_s >= from && event.time_s <= to);
        return (
          <div key={line.label} className="strip-row">
            <span className="note" style={{ width: AXIS_PX }}>
              {line.label}
            </span>
            <svg
              className="marks"
              style={{ marginRight: RIGHT_PX }}
              role="img"
              aria-label={`Événements importants de la voiture ${line.label} : ${shown.length}. Le journal les décrit.`}
            >
              {shown.map(({ event, mark }) => (
                <svg key={event.id} x={`${(100 * (event.time_s - from)) / (to - from)}%`} y="50%">
                  <title>{`${clockTime(event.time_s)} ${tell(race, event)}`}</title>
                  {/* biome-ignore lint/a11y/noStaticElementInteractions: the journal gives the same events to the keyboard. */}
                  <path
                    d={MARKS[mark].path}
                    fill={MARKS[mark].colour}
                    stroke={MARKS[mark].colour}
                    strokeWidth={2}
                    data-event={event.id}
                    onClick={() => clock.seek(event.time_s)}
                  />
                </svg>
              ))}
            </svg>
          </div>
        );
      })}
      <ul className="legend">
        {Object.values(MARKS).map(({ label, colour, path }) => (
          <li key={label}>
            <svg width="12" height="12" viewBox="-6 -6 12 12" aria-hidden="true">
              <path d={path} fill={colour} stroke={colour} strokeWidth={1.5} />
            </svg>
            {label}
          </li>
        ))}
      </ul>
    </figure>
  );
}
