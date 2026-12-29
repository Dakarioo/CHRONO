import { memo, useEffect, useMemo, useRef, useState } from 'react';
import type { Dispatch, Ui } from '../app/state';
import type { RaceEvent } from '../data/format';
import type { Race } from '../data/race';
import { clockTime } from '../data/text';
import type { Clock } from '../playback/clock';
import { useClock } from '../playback/useClock';
import { GROUPS, type Group, lastEvent, tell, typeOf } from './describe';

interface Props {
  race: Race;
  clock: Clock;
  ui: Ui;
  dispatch: Dispatch;
}

export function filterEvents(race: Race, ui: Pick<Ui, 'eventCar' | 'groups'>): RaceEvent[] {
  return race.events.filter(
    (event) =>
      ui.groups.has(typeOf(event).group) &&
      (ui.eventCar === null || event.cars.includes(ui.eventCar)),
  );
}

export function EventLog({ race, clock, ui, dispatch }: Props) {
  const { eventCar, groups } = ui;
  const events = useMemo(() => filterEvents(race, { eventCar, groups }), [race, eventCar, groups]);
  const current = useClock(clock, (c) => lastEvent(events, c.time));
  const [tracking, setTracking] = useState(true);
  const list = useRef<HTMLOListElement>(null);
  useEffect(() => {
    const row = list.current?.children[current];
    if (!tracking || !(row instanceof HTMLElement) || !list.current) return;
    // Moves the list alone: `scrollIntoView` would move the page as well.
    const { scrollTop, clientHeight } = list.current;
    const top = row.offsetTop - list.current.offsetTop;
    if (top < scrollTop || top + row.offsetHeight > scrollTop + clientHeight) {
      list.current.scrollTop = top - clientHeight / 2;
    }
  }, [current, tracking]);
  const choose = useRef((event: RaceEvent) => {
    clock.seek(event.time_s);
    const car = event.type === 'grid' ? undefined : race.ranks.get(event.cars[0]);
    if (car !== undefined) dispatch({ type: 'select', car });
  }).current;
  return (
    <section className="journal" aria-label="Journal des événements">
      <div className="filters">
        <label>
          Voiture
          <select
            value={eventCar ?? ''}
            onChange={(event) => dispatch({ type: 'eventCar', car: event.target.value || null })}
          >
            <option value="">Toutes</option>
            {race.starters.map((car) => (
              <option key={car.id} value={car.id}>
                n° {car.number}
              </option>
            ))}
          </select>
        </label>
        <fieldset>
          <legend className="hidden">Types d’événements</legend>
          {(Object.keys(GROUPS) as Group[]).map((group) => (
            <label key={group}>
              <input
                type="checkbox"
                checked={groups.has(group)}
                onChange={() => dispatch({ type: 'group', group })}
              />
              {GROUPS[group]}
            </label>
          ))}
        </fieldset>
      </div>
      <div className="summary">
        <span className="note" data-testid="event-count">
          {events.length} événements affichés sur {race.events.length}
        </span>
        <label>
          <input
            type="checkbox"
            checked={tracking}
            onChange={() => setTracking((value) => !value)}
          />
          Suivre la lecture
        </label>
      </div>
      <ol className="events scroll" ref={list}>
        {events.map((event, rank) => (
          <Row
            key={event.id}
            race={race}
            event={event}
            state={rank === current ? 'current' : rank < current ? 'past' : 'future'}
            onChoose={choose}
          />
        ))}
      </ol>
    </section>
  );
}

const Row = memo(function Row({
  race,
  event,
  state,
  onChoose,
}: {
  race: Race;
  event: RaceEvent;
  state: string;
  onChoose: (event: RaceEvent) => void;
}) {
  const { label, group } = typeOf(event);
  return (
    <li className={`${state} ${group}`} data-event={event.id}>
      <button
        type="button"
        aria-current={state === 'current' ? 'true' : undefined}
        onClick={() => onChoose(event)}
      >
        <time>{clockTime(event.time_s)}</time>
        <span className="lap">{event.lap === null ? '' : `T${event.lap}`}</span>
        <span>
          <b>{label}</b> {tell(race, event)}
        </span>
      </button>
    </li>
  );
});
