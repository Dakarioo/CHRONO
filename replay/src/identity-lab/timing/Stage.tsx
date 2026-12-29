import { useMemo } from 'react';
import type { Race } from '../../data/race';
import { clockTime, fixed } from '../../data/text';
import { type Finisher, outcomeOf, type Passage, PHASE, passageOf, type Row } from '../facts';
import { CircuitMap } from '../kit/CircuitMap';
import {
  AttemptPicker,
  ClockText,
  cell,
  LapText,
  openFact,
  SIMULATED,
  Transport,
  ViewButton,
} from '../kit/controls';
import { useFacts, useMeasure, usePhase, useRows, useSelected } from '../kit/hooks';
import { Icon, iconOf } from '../kit/icons';
import { lapMarks } from '../kit/marks';
import { Scroller } from '../kit/Scroller';
import type { StageProps } from '../kit/stage';
import { useDuel } from '../kit/trajectories';
import { icons } from './icons';
import { painter } from './painter';
import { Arrivals, DuelFigures, GapScale, Ruler, StripScale, Tape } from './Scales';

export function Stage(props: StageProps) {
  const { race, clock, ui } = props;
  return (
    <div className="face">
      <header className="top">
        <p className="brand">CHRONO</p>
        <p>
          Circuit {race.track.name}, {race.starters.length} voitures
        </p>
        <p className="simulated">{SIMULATED}</p>
        {ui.screen !== 'course' && (
          <p className="small-clock">
            <span className="word">Temps</span> <ClockText clock={clock} />
          </p>
        )}
        <p className="turn">
          Tour <LapText race={race} clock={clock} />
        </p>
      </header>
      {ui.screen === 'course' && <RaceScreen {...props} />}
      {ui.screen === 'depassement' && <Pass {...props} />}
      {ui.screen === 'resultats' && <Results {...props} />}
      <footer>
        <Transport {...props} icons={icons}>
          <Laps {...props} />
        </Transport>
      </footer>
    </div>
  );
}

/** The race as one ruler: a long stroke each time the leader completes a lap. */
function Laps({ race }: StageProps) {
  const marks = useMemo(() => lapMarks(race), [race]);
  return (
    <svg className="laps" aria-hidden="true">
      {race.events
        .filter((event) => event.type === 'overtake')
        .map((event) => (
          <rect
            key={event.id}
            x={`${(100 * event.time_s) / race.duration}%`}
            y="24"
            width="1"
            height="8"
          />
        ))}
      {marks.map(({ lap, at }) => (
        <g key={lap}>
          <rect x={`${100 * at}%`} y="14" width="1.5" height="18" />
          <text x={`${100 * at}%`} y="10">
            {lap}
          </text>
        </g>
      ))}
    </svg>
  );
}

// Screen A ----------------------------------------------------------------------------------------

function RaceScreen(props: StageProps) {
  const { race, clock } = props;
  return (
    <div className="race">
      <section className="elapsed" aria-label="Temps de course">
        <ClockText clock={clock} />
      </section>
      <section className="map" aria-label="Circuit">
        <CircuitMap {...props} painter={painter} />
        <ViewButton {...props} icons={icons} />
      </section>
      <Ruler race={race} clock={clock} />
      <Gaps {...props} />
      <div className="side">
        <Car {...props} />
        <Notes {...props} />
      </div>
    </div>
  );
}

/** Largest gap in seconds over the race, up to the next ten: the scale never changes. */
function scaleOf(race: Race): number {
  let most = 10;
  for (let car = 0; car < race.starters.length; car++) {
    race.history.gaps(car).forEach((gap, index) => {
      if (gap > most && race.history.of(car, index).lapsDown === 0) most = gap;
    });
  }
  return Math.ceil(most / 10) * 10;
}

function Gaps({ race, clock, ui, dispatch }: StageProps) {
  const rows = useRows(race, clock);
  const scale = useMemo(() => scaleOf(race), [race]);
  const half = Math.ceil(rows.length / 2);
  const part = (list: readonly Row[], from: number) => (
    <table>
      <caption className="hidden">
        Classement, places {from} à {from + list.length - 1}
      </caption>
      <colgroup>
        <col className="c-pos" />
        <col className="c-num" />
        <col className="c-who" />
        <col />
        <col className="c-gap" />
      </colgroup>
      <thead className="hidden">
        <tr>
          <th scope="col">Position</th>
          <th scope="col">Voiture</th>
          <th scope="col">Pilote</th>
          <th scope="col">Statut, et écart au meneur sur l’échelle</th>
          <th scope="col">Écart au meneur</th>
        </tr>
      </thead>
      <tbody>
        {list.map((row) => (
          <tr key={row.id} data-car={row.id} className={row.car === ui.car ? 'on' : undefined}>
            <td className="pos" {...cell('position')}>
              {row.position}
            </td>
            <td className="num">
              <button
                type="button"
                aria-pressed={row.car === ui.car}
                aria-label={`Sélectionner la voiture n° ${row.number}`}
                onClick={() => dispatch({ type: 'car', car: row.car })}
              >
                <b {...cell('number')}>{row.number}</b>
              </button>
            </td>
            <td className="who" {...cell('driver')}>
              {row.driver}
            </td>
            <td className={row.running ? 'scale' : 'scale off'}>
              {row.seconds !== null && row.running && (
                <i style={{ left: `${(100 * row.seconds) / scale}%` }} />
              )}
              <span className={row.running ? 'hidden' : 'over'} {...cell('status')}>
                {row.status}
              </span>
            </td>
            <td className="gap" {...cell('gap')}>
              {row.gap}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
  return (
    <section className="gaps" aria-labelledby="timing-gaps">
      <h3 id="timing-gaps">
        Écarts au meneur, en secondes{' '}
        <small>échelle de 0 à {scale} s, un trait toutes les 10 s</small>
      </h3>
      <div className="halves">
        {part(rows.slice(0, half), 1)}
        {part(rows.slice(half), half + 1)}
      </div>
    </section>
  );
}

function Car({ race, clock, ui }: StageProps) {
  const { who, now, own, last, best } = useSelected(race, clock, ui.car);
  return (
    <section className="car" aria-labelledby="timing-car" data-testid="lab-car">
      <h3 id="timing-car">
        <b {...cell('number')}>{who.number}</b> <span {...cell('driver')}>{who.driver}</span>
        <small {...cell('vehicle')}>{who.vehicle}</small>
        <em {...cell('state')}>{now?.state ?? own?.status}</em>
      </h3>
      <p className="speed">
        <span {...cell('speed')}>{now ? fixed(now.speed, 1) : '–'}</span>
        <small>km/h</small>
      </p>
      <Tape race={race} clock={clock} car={ui.car} />
      <dl>
        <div>
          <dt>Position</dt>
          <dd {...cell('position')}>{own?.position}</dd>
        </div>
        <div>
          <dt>Accél., m/s²</dt>
          <dd {...cell('acceleration')}>{now ? fixed(now.acceleration, 1) : '–'}</dd>
        </div>
        <div>
          <dt>Tour</dt>
          <dd {...cell('lap')}>{now?.lap ?? '–'}</dd>
        </div>
        <div>
          <dt>Dernier tour</dt>
          <dd {...cell('last')}>{last}</dd>
        </div>
        <div>
          <dt>Meilleur tour</dt>
          <dd {...cell('best')}>{best}</dd>
        </div>
      </dl>
    </section>
  );
}

function Notes(props: StageProps) {
  const { race, clock, ui } = props;
  const facts = useFacts(race, clock);
  return (
    <section className="notes" aria-labelledby="timing-notes">
      <h3 id="timing-notes">Événements</h3>
      <ol data-testid="lab-facts">
        {facts.map((fact) => (
          <li key={fact.id} className={fact.type}>
            <button
              type="button"
              aria-pressed={fact.id === ui.event}
              onClick={() => openFact(props, fact)}
            >
              <time>{clockTime(fact.time)}</time>
              <Icon set={icons} name={iconOf(fact.type)} />
              <span {...cell('fact')}>{fact.text}</span>
            </button>
          </li>
        ))}
      </ol>
    </section>
  );
}

// Screen B ----------------------------------------------------------------------------------------

function Pass(props: StageProps) {
  const { race, clock, ui } = props;
  const { attempt } = ui;
  const duel = useDuel(race, attempt);
  const passage = useMemo(() => (attempt ? passageOf(race, attempt) : null), [race, attempt]);
  if (!attempt || !passage) return <p>Aucune tentative dans cette course.</p>;
  const plot = { duel, passage, clock };
  return (
    <div className="pass">
      <DuelFigures {...plot} />
      <Pair {...props} passage={passage} />
      <section className="curve" aria-label="Écart au fil du temps">
        <GapScale {...plot} />
      </section>
      <section className="map" aria-label="Circuit">
        <CircuitMap {...props} painter={painter} duel />
        <ViewButton {...props} icons={icons} duel />
      </section>
      <section className="lanes" aria-labelledby="timing-lanes">
        <h3 id="timing-lanes">
          Trajectoires, piste dépliée <small>un trait tous les 10 m, largeur agrandie</small>
        </h3>
        <StripScale {...plot} />
      </section>
      <section className="account" aria-label="Tentative">
        <AttemptPicker {...props} icons={icons} />
        <dl>
          <div>
            <dt>Début</dt>
            <dd {...cell('started')}>{clockTime(passage.started)}</dd>
          </div>
          <div>
            <dt>Écart au début</dt>
            <dd {...cell('start-gap')}>{fixed(passage.startGap, 1)} m</dd>
          </div>
          <div className="wide">
            <dt>Manœuvre</dt>
            <dd {...cell('manoeuvre')}>
              {passage.side}, {passage.kind}, {passage.corner}
            </dd>
          </div>
          <div className={passage.success ? 'wide good' : 'wide bad'}>
            <dt>Issue</dt>
            <dd {...cell('outcome')}>
              <Icon set={icons} name={passage.success ? 'overtake' : 'overtake_failed'} />
              {passage.outcome}, {passage.reason}
            </dd>
          </div>
          {passage.lapping && (
            <div className="wide">
              <dt>Enjeu</dt>
              <dd>attardé, aucune place en jeu</dd>
            </div>
          )}
        </dl>
      </section>
    </div>
  );
}

function Pair({ race, clock, passage }: StageProps & { passage: Passage }) {
  const phase = usePhase(passage, clock);
  const attacker = useMeasure(race, clock, passage.attacker.car);
  const target = useMeasure(race, clock, passage.target.car);
  const cars = [
    { role: 'attacker', word: 'attaque', now: attacker, before: passage.attackerSpeed },
    { role: 'target', word: 'défend', now: target, before: passage.targetSpeed },
  ] as const;
  return (
    <section className="pair" aria-label="Les deux voitures">
      <p className={`phase ${phase}`} {...cell('phase')}>
        {PHASE[phase]}
      </p>
      {cars.map(({ role, word, now, before }) => {
        const who = passage[role];
        return (
          <div key={role} className={role}>
            <b {...cell(role)}>{who.number}</b>
            <p>
              {who.driver}, {who.vehicle}
              <small>
                {role === 'attacker' ? word : 'est attaquée'}, {now?.position ?? '–'}
                {now?.position === 1 ? 're' : 'e'} place
              </small>
            </p>
            <p className="value">
              {now ? fixed(now.speed, 1) : '–'} <small>km/h</small>
              <small className="then">
                <span {...cell(`${role}-speed`)}>{fixed(before, 1)}</span> à la décision
              </small>
            </p>
          </div>
        );
      })}
    </section>
  );
}

// Screen C ----------------------------------------------------------------------------------------

function Results(props: StageProps) {
  const { race, ui } = props;
  const outcome = useMemo(() => outcomeOf(race), [race]);
  const { winner, lines } = outcome;
  const half = Math.ceil(lines.length / 2);
  return (
    <div className="results">
      <section className="victory" aria-labelledby="timing-winner">
        <h3 id="timing-winner">Temps du vainqueur</h3>
        {winner ? (
          <>
            <time {...cell('winner-time')}>{winner.time}</time>
            <p>
              <b {...cell('winner')}>{winner.number}</b>
              <span>
                {winner.driver}
                <small>{winner.vehicle}</small>
              </span>
            </p>
          </>
        ) : (
          <p>Aucune voiture à l’arrivée</p>
        )}
      </section>
      <section className="counts" aria-label="Statistiques">
        <dl>
          {outcome.figures.map(({ key, label, value, detail }) => (
            <div key={key}>
              <dt>{label}</dt>
              <dd>
                <b {...cell(`figure-${key}`)}>{value}</b>
                <small>{detail}</small>
              </dd>
            </div>
          ))}
        </dl>
      </section>
      <section className="after" aria-labelledby="timing-after">
        <h3 id="timing-after">
          Arrivées après le vainqueur, en secondes <small>voitures du même tour</small>
        </h3>
        <Arrivals lines={lines} selected={ui.car} />
      </section>
      <section className="final" aria-label="Classement final">
        <Scroller className="halves" testid="lab-final" label="Tableaux du classement final">
          <Half {...props} lines={lines.slice(0, half)} name="premières voitures" />
          <Half {...props} lines={lines.slice(half)} name="voitures suivantes" />
        </Scroller>
      </section>
      <section className="notes" aria-labelledby="timing-story">
        <h3 id="timing-story">Faits de course</h3>
        <ol data-testid="lab-story">
          {outcome.story.map((fact) => (
            <li key={fact.id} className={fact.type}>
              <button
                type="button"
                aria-pressed={fact.id === ui.event}
                onClick={() => openFact(props, fact)}
              >
                <time>{clockTime(fact.time)}</time>
                <Icon set={icons} name={iconOf(fact.type)} />
                <span {...cell('fact')}>{fact.text}</span>
              </button>
            </li>
          ))}
        </ol>
      </section>
    </div>
  );
}

function Half({ ui, dispatch, lines, name }: StageProps & { lines: Finisher[]; name: string }) {
  return (
    <table>
      <caption className="hidden">Classement final, {name}</caption>
      <thead>
        <tr>
          <th scope="col">
            <span className="hidden">Position</span>
          </th>
          <th scope="col">N°</th>
          <th scope="col">Pilote</th>
          <th scope="col">Tours</th>
          <th scope="col">Temps</th>
          <th scope="col">Écart</th>
          <th scope="col">Meilleur tour</th>
          <th scope="col">Statut</th>
        </tr>
      </thead>
      <tbody>
        {lines.map((line) => (
          <tr key={line.id} data-car={line.id} className={line.car === ui.car ? 'on' : undefined}>
            <td className="pos" {...cell('position')}>
              {line.position}
            </td>
            <td className="num">
              <button
                type="button"
                disabled={line.car < 0}
                aria-pressed={line.car === ui.car}
                aria-label={`Sélectionner la voiture n° ${line.number}`}
                onClick={() => dispatch({ type: 'car', car: line.car })}
              >
                <b {...cell('number')}>{line.number}</b>
              </button>
            </td>
            <td className="who">
              <span {...cell('driver')}>{line.driver}</span>
            </td>
            <td {...cell('laps')}>{line.laps}</td>
            <td {...cell('time')}>{line.time}</td>
            <td className="gap" {...cell('gap')}>
              {line.gap}
            </td>
            <td {...cell('best')}>{line.best}</td>
            <td className="who" {...cell('status')}>
              {line.status}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
