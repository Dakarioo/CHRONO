/**
 * Controls shared by the directions: same names, same effects, same keyboard. Only their place and
 * their look change, so that a direction is never judged easier because it has another player.
 */

import type { ReactNode } from 'react';
import type { Attempt } from '../../data/format';
import type { Race } from '../../data/race';
import { clockTime } from '../../data/text';
import { carLabel } from '../../events/describe';
import { sequenceOf } from '../../events/Overtakes';
import { type Clock, RATES, type Rate } from '../../playback/clock';
import { useClock, useTime } from '../../playback/useClock';
import type { Fact, Passage } from '../facts';
import type { LabDispatch } from '../state';
import { useKnown } from './hooks';
import { Icon, type IconSet } from './icons';
import type { StageProps } from './stage';

export const cell = (name: string) => ({ 'data-cell': name });

/** Time of the race, tenth by tenth. */
export function ClockText({ clock }: { clock: Clock }) {
  const text = useClock(clock, (c) => clockTime(c.time));
  return (
    <time className="clock" {...cell('clock')}>
      {text}
    </time>
  );
}

/** Lap of the leader, on the number of laps of the race. */
export function LapText({ race, clock }: { race: Race; clock: Clock }) {
  const done = useClock(clock, (c) => {
    const [leader] = race.history.standings(race.history.indexAt(c.time));
    return leader.laps;
  });
  const { laps } = race.manifest.race;
  return (
    <span className="lap" {...cell('lap')}>
      {Math.min(laps, done + 1)}/{laps}
    </span>
  );
}

interface TransportProps {
  race: Race;
  clock: Clock;
  icons: IconSet;
  /** Decoration of the time line, under the slider. */
  children?: ReactNode;
}

export function Transport({ race, clock, icons, children }: TransportProps) {
  const playing = useClock(clock, (c) => c.playing);
  const rate = useClock(clock, (c) => c.rate);
  const time = useTime(clock, 0.1);
  return (
    <fieldset className="transport">
      <legend className="hidden">Lecture</legend>
      <button
        type="button"
        className="play"
        aria-label={playing ? 'Pause' : 'Lecture'}
        onClick={() => clock.toggle()}
      >
        <Icon set={icons} name={playing ? 'pause' : 'play'} />
      </button>
      <button type="button" aria-label="Reculer de 5 s" onClick={() => clock.skip(-5)}>
        <Icon set={icons} name="back" />
      </button>
      <button type="button" aria-label="Avancer de 5 s" onClick={() => clock.skip(5)}>
        <Icon set={icons} name="forward" />
      </button>
      <label className="rate">
        <span className="hidden">Vitesse de lecture</span>
        <select
          value={rate}
          onChange={(event) => clock.setRate(Number(event.target.value) as Rate)}
        >
          {RATES.map((value) => (
            <option key={value} value={value}>
              {String(value).replace('.', ',')}×
            </option>
          ))}
        </select>
      </label>
      <div className="scrub">
        {children}
        <input
          type="range"
          aria-label="Instant de la course"
          aria-valuetext={clockTime(time)}
          min={0}
          max={race.duration}
          step={0.1}
          value={time}
          onChange={(event) => clock.seek(Number(event.target.value))}
        />
      </div>
      <span className="total">{clockTime(race.duration)}</span>
    </fieldset>
  );
}

export function watchAttempt(
  race: Race,
  clock: Clock,
  dispatch: LabDispatch,
  attempt: Attempt,
): void {
  dispatch({ type: 'attempt', attempt, car: race.ranks.get(attempt.attacker) ?? 0 });
  clock.playSequence(sequenceOf(attempt, race.duration));
}

/** Go to an event of the journal: its instant, its car, and its attempt if it has one. */
export function openFact({ race, clock, ui, dispatch }: StageProps, fact: Fact): void {
  clock.seek(fact.time);
  // The results do not show the race: the event is seen on the first screen.
  if (ui.screen === 'resultats') dispatch({ type: 'screen', id: 'course' });
  dispatch({
    type: 'event',
    id: fact.id,
    car: fact.cars[0] ?? -1,
    attempt: race.attempts.find((item) => item.id === fact.attempt) ?? null,
  });
}

const name = (race: Race, item: Attempt) =>
  `${clockTime(item.started_s)}, ${carLabel(race, item.attacker)} attaque ${carLabel(race, item.target)}`;

/** Choice of an attempt, and its replay. */
export function AttemptPicker({ icons, ...stage }: StageProps & { icons: IconSet }) {
  const { race, clock, ui, dispatch } = stage;
  const loop = useClock(clock, (c) => c.sequence?.loop ?? false);
  const slow = useClock(clock, (c) => c.rate === 0.5);
  const { attempt } = ui;
  if (!attempt) return null;
  const rank = race.attempts.indexOf(attempt);
  const go = (item: Attempt | undefined) => item && watchAttempt(race, clock, dispatch, item);
  const groups = [
    ['Pour une place', race.attempts.filter((item) => !item.lapping)],
    ['Sur un attardé', race.attempts.filter((item) => item.lapping)],
  ] as const;
  return (
    <fieldset className="picker">
      <legend className="hidden">Tentative</legend>
      <button
        type="button"
        aria-label="Tentative précédente"
        disabled={rank <= 0}
        onClick={() => go(race.attempts[rank - 1])}
      >
        <Icon set={icons} name="previous" />
      </button>
      <select
        aria-label="Tentative affichée"
        value={attempt.id}
        onChange={(event) =>
          go(race.attempts.find((item) => item.id === Number(event.target.value)))
        }
      >
        {groups.map(([label, items]) => (
          <optgroup key={label} label={`${label} (${items.length})`}>
            {items.map((item) => (
              <option key={item.id} value={item.id}>
                {name(race, item)}
              </option>
            ))}
          </optgroup>
        ))}
      </select>
      <button
        type="button"
        aria-label="Tentative suivante"
        disabled={rank >= race.attempts.length - 1}
        onClick={() => go(race.attempts[rank + 1])}
      >
        <Icon set={icons} name="next" />
      </button>
      <button
        type="button"
        className="again"
        onClick={() => {
          clock.playSequence({ ...sequenceOf(attempt, race.duration), loop });
        }}
      >
        <Icon set={icons} name="replay" />
        <span>Relire</span>
      </button>
      <button
        type="button"
        aria-pressed={loop}
        onClick={() => {
          if (!clock.sequence) clock.playSequence(sequenceOf(attempt, race.duration));
          clock.setLoop(!loop);
        }}
      >
        <Icon set={icons} name="loop" />
        <span>En boucle</span>
      </button>
      <button type="button" aria-pressed={slow} onClick={() => clock.setRate(slow ? 1 : 0.5)}>
        <Icon set={icons} name="slow" />
        <span>Ralenti</span>
      </button>
    </fieldset>
  );
}

/** Whole track, or the cars that matter from close up. */
export function ViewButton({
  race,
  ui,
  dispatch,
  icons,
  duel = false,
}: StageProps & { icons: IconSet; duel?: boolean }) {
  const on = duel ? ui.near : ui.follow;
  const near = duel ? 'Suivre les deux voitures' : `Suivre le n° ${race.starters[ui.car].number}`;
  return (
    <button
      type="button"
      className="view"
      data-over-map
      onClick={() => dispatch({ type: duel ? 'near' : 'follow' })}
    >
      <Icon set={icons} name={on ? 'far' : 'near'} />
      <span>{on ? 'Tout le circuit' : near}</span>
    </button>
  );
}

/** Said on every screen of every direction. */
export const SIMULATED = 'Course simulée';

interface OutcomeProps {
  passage: Passage;
  clock: Clock;
  icons: IconSet;
  className?: string;
}

/**
 * Outcome of an attempt, once the engine has recorded it, as in CHRONO Replay. Given before, it
 * would contradict the state of the attempt and leave nothing to watch.
 */
export function OutcomeLine({ passage, clock, icons, className = '' }: OutcomeProps) {
  const { success, outcome, reason } = passage;
  const known = useKnown(passage, clock);
  const tone = success ? 'good' : 'bad';
  return (
    <div className={known ? `${className} ${tone}` : className}>
      <dt>Issue</dt>
      <dd {...cell('outcome')}>
        {known ? (
          <>
            <Icon set={icons} name={success ? 'overtake' : 'overtake_failed'} />{' '}
            {[outcome, reason].filter(Boolean).join(', ')}
          </>
        ) : (
          'connue à la fin'
        )}
      </dd>
    </div>
  );
}
