import { useMemo, useState } from 'react';
import type { Dispatch, Ui } from '../app/state';
import { Icon } from '../components/icons';
import type { Attempt } from '../data/format';
import type { Race } from '../data/race';
import { clockTime, fixed, speed } from '../data/text';
import type { Clock, Sequence } from '../playback/clock';
import { useClock } from '../playback/useClock';
import { carLabel, outcomeText, reasonText } from './describe';

/** Seconds shown before the attempt begins, and after it ends. */
export const LEAD_IN_S = 4;
export const LEAD_OUT_S = 3;

/** Part of the race to watch again. The recorded times of the attempt give it, nothing else. */
export function sequenceOf(attempt: Attempt, duration: number): Sequence {
  const end = attempt.ended_s ?? attempt.started_s;
  return {
    from: Math.max(0, attempt.started_s - LEAD_IN_S),
    to: Math.min(duration, end + LEAD_OUT_S),
    loop: false,
  };
}

interface Props {
  race: Race;
  clock: Clock;
  ui: Ui;
  dispatch: Dispatch;
}

export function watch(race: Race, clock: Clock, dispatch: Dispatch, attempt: Attempt): void {
  dispatch({ type: 'watch', attempt, attacker: race.ranks.get(attempt.attacker) ?? 0 });
  clock.playSequence(sequenceOf(attempt, race.duration));
}

export function Overtakes({ race, clock, ui, dispatch }: Props) {
  const [outcome, setOutcome] = useState('all');
  const [lapping, setLapping] = useState(true);
  const [own, setOwn] = useState(false);
  const selected = ui.selected === null ? null : race.starters[ui.selected].id;
  const attempts = useMemo(
    () =>
      race.attempts.filter(
        (item) =>
          (outcome === 'all' || (item.outcome === 'success') === (outcome === 'success')) &&
          (lapping || !item.lapping) &&
          (!own || item.attacker === selected || item.target === selected),
      ),
    [race, outcome, lapping, own, selected],
  );
  return (
    <section className="journal" aria-label="Tentatives de dépassement">
      <div className="filters">
        <label>
          Issue
          <select value={outcome} onChange={(event) => setOutcome(event.target.value)}>
            <option value="all">Toutes</option>
            <option value="success">Réussies</option>
            <option value="other">Sans succès</option>
          </select>
        </label>
        <fieldset>
          <legend className="hidden">Tentatives affichées</legend>
          <label>
            <input type="checkbox" checked={lapping} onChange={() => setLapping((v) => !v)} />
            Attardés compris
          </label>
          <label>
            <input
              type="checkbox"
              checked={own}
              disabled={selected === null}
              onChange={() => setOwn((v) => !v)}
            />
            Voiture sélectionnée seulement
          </label>
        </fieldset>
      </div>
      <p className="note">
        {attempts.length} tentatives affichées sur {race.attempts.length}. Choisissez-en une pour la
        revoir.
      </p>
      <ol className="events scroll">
        {attempts.map((item) => (
          <li
            key={item.id}
            className={item.outcome === 'success' ? 'success' : 'failure'}
            data-attempt={item.id}
          >
            <button
              type="button"
              aria-pressed={ui.watched?.id === item.id}
              onClick={() => watch(race, clock, dispatch, item)}
            >
              <time>{clockTime(item.started_s)}</time>
              <span>
                <b>
                  {carLabel(race, item.attacker)} attaque {carLabel(race, item.target)}
                </b>
                {item.lapping && ' (attardé)'}
                <br />
                {outcomeText(item)}
                {item.outcome !== 'success' && ` : ${reasonText(item.reason)}`}
              </span>
            </button>
          </li>
        ))}
      </ol>
    </section>
  );
}

/** Attempt being watched again: its facts, its progress, and its outcome once it is known. */
export function WatchBar({ race, clock, ui, dispatch }: Props) {
  const attempt = ui.watched;
  const phase = useClock(clock, (c) => {
    if (!attempt) return 'none';
    if (c.time < attempt.started_s - 1e-6) return 'before';
    return attempt.ended_s === null || c.time < attempt.ended_s - 1e-6 ? 'during' : 'after';
  });
  const loop = useClock(clock, (c) => c.sequence?.loop ?? false);
  const slow = useClock(clock, (c) => c.rate === 0.5);
  if (!attempt) return null;
  const text = {
    none: '',
    before: `La tentative commence à ${clockTime(attempt.started_s)}`,
    during: 'Tentative en cours',
    after: `${outcomeText(attempt)} : ${reasonText(attempt.reason)}`,
  }[phase];
  return (
    <section className="watch" aria-label="Relecture d’une tentative" data-testid="watch">
      <p>
        <strong>
          {carLabel(race, attempt.attacker)} attaque {carLabel(race, attempt.target)}
        </strong>
        {attempt.lapping && ', un attardé'},{' '}
        {attempt.side === 'left' ? 'par la gauche' : 'par la droite'},{' '}
        {attempt.kind === 'straight' ? 'en ligne droite' : 'au freinage'}
        <span className="note">
          Au début : {fixed(attempt.start_gap_m, 1)} m d’écart, {speed(attempt.attacker_speed_mps)}{' '}
          contre {speed(attempt.target_speed_mps)}
        </span>
      </p>
      <p className={`phase ${phase}`} role="status" data-testid="watch-phase">
        {text}
      </p>
      <div className="buttons">
        <button
          type="button"
          onClick={() => clock.playSequence({ ...sequenceOf(attempt, race.duration), loop })}
        >
          Relire
        </button>
        <button type="button" aria-pressed={loop} onClick={() => clock.setLoop(!loop)}>
          En boucle
        </button>
        <button type="button" aria-pressed={slow} onClick={() => clock.setRate(slow ? 1 : 0.5)}>
          Ralenti
        </button>
        <button
          type="button"
          aria-label="Fermer la relecture"
          onClick={() => {
            clock.endSequence();
            dispatch({ type: 'unwatch' });
          }}
        >
          <Icon name="close" />
        </button>
      </div>
    </section>
  );
}
