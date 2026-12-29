import { type MouseEvent, useCallback, useEffect, useMemo, useRef, useState } from 'react';
import type { Dispatch, Ui } from '../app/state';
import type { RaceEvent } from '../data/format';
import type { Race } from '../data/race';
import { clockTime } from '../data/text';
import { GROUPS, type Group, tell, typeOf } from '../events/describe';
import { filterEvents } from '../events/EventLog';
import { type Clock, RATES } from '../playback/clock';
import { useClock } from '../playback/useClock';
import { Icon } from './icons';

const LANES = Object.keys(GROUPS) as Group[];
const LANE_PX = 7;
/** Distance to an event, in pixels, within which the pointer finds it. */
const REACH_PX = 8;

interface Props {
  race: Race;
  clock: Clock;
  ui: Ui;
  dispatch: Dispatch;
}

export function Timeline({ race, clock, ui, dispatch }: Props) {
  return (
    <section className="timeline" aria-label="Lecture">
      <Strip race={race} clock={clock} ui={ui} dispatch={dispatch} />
      <Slider clock={clock} />
      <Controls race={race} clock={clock} />
    </section>
  );
}

/** Events along the race, one line for each group. The journal is their readable form. */
function Strip({ race, clock, ui, dispatch }: Props) {
  const { eventCar, groups } = ui;
  const events = useMemo(() => filterEvents(race, { eventCar, groups }), [race, eventCar, groups]);
  const [found, setFound] = useState<{ event: RaceEvent; x: number } | null>(null);
  const share = useCallback((time: number) => `${(100 * time) / race.duration}%`, [race]);
  const leader = race.laps.find((item) => item.car === race.result.classification[0].car);
  const nearest = (pointer: MouseEvent) => {
    const { left, top, width } = pointer.currentTarget.getBoundingClientRect();
    const lane = Math.floor((pointer.clientY - top) / LANE_PX);
    let best: { event: RaceEvent; x: number } | null = null;
    let least = Infinity;
    for (const event of events) {
      const x = (width * event.time_s) / race.duration;
      const away = Math.abs(x - (pointer.clientX - left));
      // Among the events at hand, those of the line under the pointer come first.
      const rank = away + (LANES.indexOf(typeOf(event).group) === lane ? 0 : REACH_PX);
      if (away <= REACH_PX && rank < least) {
        least = rank;
        best = { event, x };
      }
    }
    return best;
  };
  const marks = useMemo(
    () =>
      events.map((event) => {
        const { group } = typeOf(event);
        const y = LANES.indexOf(group) * LANE_PX;
        const x = share(event.time_s);
        return (
          <line
            key={event.id}
            className={`${group} ${event.type}`}
            x1={x}
            x2={x}
            y1={y + 1}
            y2={y + LANE_PX - 1}
          />
        );
      }),
    [events, share],
  );
  return (
    <div className="strip-events">
      {/* biome-ignore lint/a11y/noStaticElementInteractions lint/a11y/useKeyWithClickEvents: the journal gives the same events to the keyboard. */}
      <div
        onMouseMove={(event) => setFound(nearest(event))}
        onMouseLeave={() => setFound(null)}
        onClick={(event) => {
          const hit = nearest(event);
          if (!hit) return;
          clock.seek(hit.event.time_s);
          const car = race.ranks.get(hit.event.cars[0]);
          if (car !== undefined && hit.event.type !== 'grid') dispatch({ type: 'select', car });
        }}
      >
        <svg height={LANES.length * LANE_PX} aria-hidden="true">
          {leader?.laps.map((lap) => (
            <line
              key={lap.lap}
              className="lap-mark"
              x1={share(lap.end_s)}
              x2={share(lap.end_s)}
              y1={0}
              y2="100%"
            />
          ))}
          {marks}
        </svg>
        {found && (
          <p className="tip" style={{ left: `clamp(8rem, ${found.x}px, calc(100% - 8rem))` }}>
            {clockTime(found.event.time_s)} {tell(race, found.event)}
          </p>
        )}
      </div>
    </div>
  );
}

function Slider({ clock }: { clock: Clock }) {
  const input = useRef<HTMLInputElement>(null);
  useEffect(() => {
    // Written without React. While the race plays, moves too small to be seen are left out: painting
    // the slider at each image costs more than drawing the cars.
    const visible = clock.duration / 2000;
    let written = -1;
    const show = () => {
      const element = input.current;
      if (!element || (clock.playing && Math.abs(clock.time - written) < visible)) return;
      written = clock.time;
      element.value = String(clock.time);
      element.style.setProperty('--done', `${(100 * clock.time) / clock.duration}%`);
      const text = `${clockTime(clock.time, 0)} sur ${clockTime(clock.duration, 0)}`;
      if (element.getAttribute('aria-valuetext') !== text) {
        element.setAttribute('aria-valuetext', text);
      }
    };
    show();
    return clock.subscribe(show);
  }, [clock]);
  return (
    <input
      ref={input}
      type="range"
      min={0}
      max={clock.duration}
      step="any"
      defaultValue={0}
      aria-label="Instant de la course"
      onChange={(event) => clock.seek(Number(event.target.value))}
    />
  );
}

function Controls({ race, clock }: { race: Race; clock: Clock }) {
  const playing = useClock(clock, (c) => c.playing);
  const rate = useClock(clock, (c) => c.rate);
  const time = useClock(clock, (c) => clockTime(c.time));
  const { history, starters, manifest } = race;
  const lap = useClock(clock, (c) => {
    const index = history.indexAt(c.time);
    const done = Math.max(...starters.map((_, car) => history.of(car, index).laps));
    return Math.min(done + 1, manifest.race.laps);
  });
  const step = clock.sampling.toLocaleString('fr-FR');
  return (
    <div className="controls">
      <div className="buttons">
        <button type="button" onClick={() => clock.seek(0)} aria-label="Début de la course">
          <Icon name="start" />
        </button>
        <button type="button" onClick={() => clock.skip(-5)} aria-label="Reculer de 5 s">
          <Icon name="back" />
        </button>
        <button
          type="button"
          onClick={() => clock.step(-1)}
          aria-label="Relevé précédent"
          title={`Relevé précédent (${step} s)`}
        >
          <Icon name="previous" />
        </button>
        <button
          type="button"
          className="main"
          onClick={() => clock.toggle()}
          aria-label={playing ? 'Pause' : 'Lecture'}
        >
          <Icon name={playing ? 'pause' : 'play'} />
        </button>
        <button
          type="button"
          onClick={() => clock.step(1)}
          aria-label="Relevé suivant"
          title={`Relevé suivant (${step} s)`}
        >
          <Icon name="next" />
        </button>
        <button type="button" onClick={() => clock.skip(5)} aria-label="Avancer de 5 s">
          <Icon name="forward" />
        </button>
        <button
          type="button"
          onClick={() => clock.seek(clock.duration)}
          aria-label="Fin de la course"
        >
          <Icon name="end" />
        </button>
      </div>
      <p className="clock">
        <strong data-testid="time">{time}</strong> / {clockTime(clock.duration)}
        <span className="note">
          Tour {lap} sur {manifest.race.laps}
        </span>
      </p>
      <fieldset className="segmented rates">
        <legend className="hidden">Vitesse de lecture</legend>
        {RATES.map((value) => (
          <button
            key={value}
            type="button"
            aria-pressed={rate === value}
            onClick={() => clock.setRate(value)}
          >
            {value.toLocaleString('fr-FR')}×
          </button>
        ))}
      </fieldset>
    </div>
  );
}
