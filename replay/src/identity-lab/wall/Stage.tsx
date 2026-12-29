import { useCallback, useMemo } from 'react';
import { clockTime, fixed } from '../../data/text';
import type { Clock } from '../../playback/clock';
import { useClock } from '../../playback/useClock';
import {
  type Entrant,
  measureAt,
  modelsOf,
  outcomeOf,
  type Passage,
  PHASE,
  passageOf,
} from '../facts';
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
import { useFacts, useMeasure, usePhase, useRows, useSelected, useSeries } from '../kit/hooks';
import { Icon, iconOf } from '../kit/icons';
import { marksOfRace } from '../kit/marks';
import { Scroller } from '../kit/Scroller';
import type { StageProps } from '../kit/stage';
import { Trace, type TraceScene } from '../kit/Trace';
import { useDuel } from '../kit/trajectories';
import { GapPlot, StripPlot } from './Duel';
import { icons } from './icons';
import { painter } from './painter';

export function Stage(props: StageProps) {
  const { ui } = props;
  return (
    <div className="board">
      <Status {...props} />
      {ui.screen === 'course' && <Race {...props} />}
      {ui.screen === 'depassement' && <Pass {...props} />}
      {ui.screen === 'resultats' && <Results {...props} />}
      <footer className="deck">
        <Transport {...props} icons={icons}>
          <Lanes {...props} />
        </Transport>
      </footer>
    </div>
  );
}

/** The line that never goes away: what time it is, and how the race stands. */
function Status({ race, clock }: StageProps) {
  const rows = useRows(race, clock);
  const [leader, second] = rows;
  const running = rows.filter((row) => row.running).length;
  return (
    <header className="status">
      <p className="brand">CHRONO</p>
      <dl>
        <div className="now">
          <dt>Temps</dt>
          <dd>
            <ClockText clock={clock} />
          </dd>
        </div>
        <div>
          <dt>Tour</dt>
          <dd>
            <LapText race={race} clock={clock} />
          </dd>
        </div>
        <div>
          <dt>Meneur</dt>
          <dd>{leader.number}</dd>
        </div>
        <div>
          <dt>Écart au 2e</dt>
          <dd>{second?.gap ?? '–'}</dd>
        </div>
        <div>
          <dt>En piste</dt>
          <dd>
            {running}/{rows.length}
          </dd>
        </div>
      </dl>
      <p className="simulated">{SIMULATED}</p>
    </header>
  );
}

function Lanes({ race }: StageProps) {
  const marks = useMemo(() => marksOfRace(race), [race]);
  return (
    <svg className="lanes" aria-hidden="true">
      {marks.map(({ id, at, sign, lapping }) => (
        <rect
          key={id}
          className={sign}
          x={`${100 * at}%`}
          y={sign === 'overtake' ? (lapping ? 6 : 0) : 16}
          width="2"
          height={sign === 'overtake' ? (lapping ? 6 : 12) : 8}
        />
      ))}
    </svg>
  );
}

export function Shape({ model }: { model: number }) {
  return (
    <svg className="shape" viewBox="-12 -12 24 24" aria-hidden="true">
      {model === 0 && <rect x="-8" y="-8" width="16" height="16" />}
      {model === 1 && <circle r="9" />}
      {model === 2 && <path d="M0-11L11 0 0 11-11 0z" />}
    </svg>
  );
}

function Models({ race }: StageProps) {
  return (
    <ul className="models" aria-label="Modèles" data-over-map>
      {modelsOf(race).map(({ id, name }, model) => (
        <li key={id}>
          <Shape model={model} /> {name}
        </li>
      ))}
    </ul>
  );
}

// Screen A ----------------------------------------------------------------------------------------

function Race(props: StageProps) {
  return (
    <div className="race">
      <Tower {...props} />
      <section className="cell plan" aria-label="Circuit">
        <CircuitMap {...props} painter={painter} />
        <Models {...props} />
        <ViewButton {...props} icons={icons} />
      </section>
      <Car {...props} />
      <States {...props} />
      <Journal {...props} />
    </div>
  );
}

const gainOf = (places: number) => (places > 0 ? 'up' : places < 0 ? 'down' : 'same');

function Tower({ race, clock, ui, dispatch }: StageProps) {
  const rows = useRows(race, clock);
  return (
    <section className="cell tower" aria-labelledby="wall-tower">
      <h3 id="wall-tower">Classement</h3>
      <table>
        <thead className="hidden">
          <tr>
            <th scope="col">Position</th>
            <th scope="col">Voiture</th>
            <th scope="col">Pilote</th>
            <th scope="col">Places</th>
            <th scope="col">Statut</th>
            <th scope="col">Écart au meneur</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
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
                  <Shape model={row.model} />
                  <b {...cell('number')}>{row.number}</b>
                </button>
              </td>
              <td className="who" {...cell('driver')}>
                {row.driver}
              </td>
              {/* One column for two facts: the places while the car runs, then how it ended. */}
              <td className={!row.running ? 'hidden' : gainOf(row.gained)}>
                {row.gained > 0 ? `▲${row.gained}` : row.gained < 0 ? `▼${-row.gained}` : '='}
              </td>
              <td className={row.running ? 'hidden' : 'over'} {...cell('status')}>
                {row.status}
              </td>
              <td className="gap" {...cell('gap')}>
                {row.gap}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}

const SPAN_S = 60;
/** Room of the marks of the speed, at the left: laid on the curve, they would hide a part of it. */
const MARKS_PX = 28;

function speedLine({ context, width, height, tokens, series, ...scene }: TraceScene): void {
  const { first, last, top } = scene;
  const x = (time: number) => MARKS_PX + (scene.x(time) * (width - MARKS_PX)) / width;
  const y = (speed: number) => height - 1 - (speed / top) * (height - 4);
  context.lineWidth = 1;
  context.strokeStyle = tokens['--chart-grid'];
  context.font = `11px ${tokens['--font-figure']}`;
  for (let mark = 100; mark < top * 3.6; mark += 100) {
    const at = Math.round(y(mark / 3.6)) + 0.5;
    context.beginPath();
    context.moveTo(MARKS_PX, at);
    context.lineTo(width, at);
    context.stroke();
    context.fillStyle = tokens['--text-muted'];
    context.fillText(String(mark), 0, at + 4);
  }
  context.lineWidth = Number(tokens['--chart-width']) || 1.5;
  context.strokeStyle = tokens['--chart-line'];
  context.beginPath();
  for (let k = first; k <= last; k++) {
    context.lineTo(x(series.time[k]), y(series.speed[k]));
  }
  context.stroke();
}

/** Selected car: figures first, then the last minute. */
function Car({ race, clock, ui }: StageProps) {
  const { who, now, own, last, best } = useSelected(race, clock, ui.car);
  const series = useSeries(race, ui.car);
  // Up to 1.5 g on each side: enough for the three models, and the same bar for all.
  const push = now ? Math.max(-1, Math.min(1, now.acceleration / 15)) : 0;
  return (
    <section className="cell car" aria-labelledby="wall-car" data-testid="lab-car">
      <h3 id="wall-car">
        Voiture <b {...cell('number')}>{who.number}</b>{' '}
        <span {...cell('driver')}>{who.driver}</span>
        <small {...cell('vehicle')}>{who.vehicle}</small>
      </h3>
      <p className={`lamp ${now?.code ?? 'gone'}`} {...cell('state')}>
        {now?.state ?? own?.status}
      </p>
      <dl className="big">
        <div>
          <dt>Vitesse, km/h</dt>
          <dd {...cell('speed')}>{now ? fixed(now.speed, 1) : '–'}</dd>
        </div>
        <div>
          <dt>Accélération, m/s²</dt>
          <dd {...cell('acceleration')}>{now ? fixed(now.acceleration, 1) : '–'}</dd>
        </div>
      </dl>
      <div className="push" aria-hidden="true">
        <i style={{ transform: `scaleX(${push})` }} className={push < 0 ? 'brake' : 'drive'} />
      </div>
      <Trace
        clock={clock}
        series={series}
        span={SPAN_S}
        paint={speedLine}
        label={`Vitesse de la voiture n° ${who.number}, 60 dernières secondes`}
      />
      <dl className="lines">
        <div>
          <dt>Position</dt>
          <dd {...cell('position')}>{own?.position}</dd>
        </div>
        <div>
          <dt>Écart devant</dt>
          <dd>{own?.ahead}</dd>
        </div>
        <div>
          <dt>Tour en cours</dt>
          <dd {...cell('lap')}>{now?.lap ?? '–'}</dd>
        </div>
        <div>
          <dt>Dernier tour</dt>
          <dd {...cell('last')}>{last}</dd>
        </div>
        <div>
          <dt>Son meilleur tour</dt>
          <dd {...cell('best')}>{best}</dd>
        </div>
      </dl>
    </section>
  );
}

const SHORT: Record<string, string> = {
  grid: 'Grille',
  launch: 'Départ',
  return: 'Retour',
  attack: 'Attaque',
  free: 'Libre',
  behind: 'Derrière',
  held: 'Retenue',
};

/** One lamp for each car, always at the same place: the eye goes to the one that changes. */
function States({ race, clock, ui, dispatch }: StageProps) {
  const codes = useClock(
    clock,
    useCallback(
      (c: Clock) =>
        race.starters.map((_, car) => measureAt(race, car, c.time)?.code ?? 'gone').join(),
      [race],
    ),
  ).split(',');
  return (
    <section className="cell states" aria-labelledby="wall-states">
      <h3 id="wall-states">État des voitures</h3>
      <ul>
        {race.starters.map((car, rank) => (
          <li key={car.id}>
            <button
              type="button"
              className={`lamp ${codes[rank]}`}
              aria-pressed={rank === ui.car}
              onClick={() => dispatch({ type: 'car', car: rank })}
            >
              <b>{car.number}</b> {SHORT[codes[rank]] ?? 'Arrivée'}
            </button>
          </li>
        ))}
      </ul>
    </section>
  );
}

function Journal(props: StageProps) {
  const { race, clock, ui } = props;
  const facts = useFacts(race, clock);
  return (
    <section className="cell journal" aria-labelledby="wall-journal">
      <h3 id="wall-journal">Événements</h3>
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
  if (!attempt || !passage) return <p className="cell">Aucune tentative dans cette course.</p>;
  return (
    <div className="pass">
      <section className="cell plan" aria-label="Circuit">
        <CircuitMap {...props} painter={painter} duel />
        <Models {...props} />
        <ViewButton {...props} icons={icons} duel />
      </section>
      <section className="cell order" aria-label="Tentative">
        <AttemptPicker {...props} icons={icons} />
        <Steps passage={passage} clock={clock} />
        <Versus {...props} passage={passage} />
      </section>
      <section className="cell strip" aria-labelledby="wall-strip">
        <h3 id="wall-strip">Trajectoires, piste dépliée</h3>
        <StripPlot duel={duel} passage={passage} clock={clock} />
      </section>
      <section className="cell gapping" aria-labelledby="wall-gap">
        <h3 id="wall-gap">Écart entre les deux voitures, m</h3>
        <GapPlot duel={duel} passage={passage} clock={clock} />
      </section>
    </div>
  );
}

/** What has been done and what is left, like the list of a procedure. */
function Steps({ passage, clock }: { passage: Passage; clock: Clock }) {
  const phase = usePhase(passage, clock);
  const steps = [
    { key: 'during', name: 'Décision', time: passage.started },
    { key: 'level', name: 'À hauteur', time: passage.level },
    { key: 'after', name: passage.outcome, time: passage.ended },
  ];
  const time = useClock(
    clock,
    (c) => steps.filter((s) => s.time !== null && s.time <= c.time + 1e-6).length,
  );
  return (
    <>
      <p className={`lamp phase ${phase}`} {...cell('phase')}>
        {PHASE[phase]}
      </p>
      <ol className="steps">
        {steps.map((step, rank) => (
          <li key={step.key} className={rank < time && step.time !== null ? 'done' : 'to-do'}>
            <span>{step.name}</span>
            <time>{step.time === null ? 'jamais' : clockTime(step.time, 2)}</time>
          </li>
        ))}
      </ol>
    </>
  );
}

function Versus({ race, clock, passage }: StageProps & { passage: Passage }) {
  const { attacker, target } = passage;
  const [a, b] = [useMeasure(race, clock, attacker.car), useMeasure(race, clock, target.car)];
  const head = (who: Entrant, role: string) => (
    <th scope="col" className={role}>
      <Shape model={who.model} />
      <b {...cell(role)}>{who.number}</b>
      <small>
        {who.driver}, {who.vehicle}
      </small>
    </th>
  );
  return (
    <>
      <table className="versus">
        <thead>
          <tr>
            <td />
            {head(attacker, 'attacker')}
            {head(target, 'target')}
          </tr>
        </thead>
        <tbody>
          <tr>
            <th scope="row">Vitesse, km/h</th>
            <td>{a ? fixed(a.speed, 1) : '–'}</td>
            <td>{b ? fixed(b.speed, 1) : '–'}</td>
          </tr>
          <tr>
            <th scope="row">à la décision</th>
            <td {...cell('attacker-speed')}>{fixed(passage.attackerSpeed, 1)}</td>
            <td {...cell('target-speed')}>{fixed(passage.targetSpeed, 1)}</td>
          </tr>
          <tr>
            <th scope="row">Position</th>
            <td>{a?.position ?? '–'}</td>
            <td>{b?.position ?? '–'}</td>
          </tr>
          <tr>
            <th scope="row">État</th>
            <td>{a?.state ?? '–'}</td>
            <td>{b?.state ?? '–'}</td>
          </tr>
        </tbody>
      </table>
      <dl className="lines">
        <div>
          <dt>Début</dt>
          <dd {...cell('started')}>{clockTime(passage.started)}</dd>
        </div>
        <div>
          <dt>Durée</dt>
          <dd {...cell('lasted')}>
            {passage.lasted === null ? '–' : `${fixed(passage.lasted, 1)} s`}
          </dd>
        </div>
        <div>
          <dt>Écart au début</dt>
          <dd {...cell('start-gap')}>{fixed(passage.startGap, 1)} m</dd>
        </div>
        <div>
          <dt>Manœuvre</dt>
          <dd {...cell('manoeuvre')}>
            {passage.side}, {passage.kind}, {passage.corner}
          </dd>
        </div>
        <div className={passage.success ? 'good' : 'bad'}>
          <dt>Issue</dt>
          <dd {...cell('outcome')}>
            <Icon set={icons} name={passage.success ? 'overtake' : 'overtake_failed'} />{' '}
            {passage.outcome}, {passage.reason}
          </dd>
        </div>
        {passage.lapping && (
          <div>
            <dt>Enjeu</dt>
            <dd>attardé, aucune place en jeu</dd>
          </div>
        )}
      </dl>
    </>
  );
}

// Screen C ----------------------------------------------------------------------------------------

function Results(props: StageProps) {
  const { race, ui, dispatch } = props;
  const outcome = useMemo(() => outcomeOf(race), [race]);
  const { winner } = outcome;
  return (
    <div className="results">
      <section className="cell verdict" aria-labelledby="wall-winner">
        <h3 id="wall-winner">Vainqueur</h3>
        {winner ? (
          <p>
            <b {...cell('winner')}>{winner.number}</b>
            <span>
              {winner.driver}
              <small>{winner.vehicle}</small>
            </span>
            <time {...cell('winner-time')}>{winner.time}</time>
          </p>
        ) : (
          <p>Aucune voiture à l’arrivée</p>
        )}
      </section>
      <section className="cell final" aria-labelledby="wall-final">
        <h3 id="wall-final">Classement final</h3>
        <Scroller className="scroll-x" label="Tableau du classement final">
          <table data-testid="lab-final">
            <thead>
              <tr>
                <th scope="col">Pos.</th>
                <th scope="col">N°</th>
                <th scope="col">Pilote</th>
                <th scope="col" className="extra">
                  Véhicule
                </th>
                <th scope="col" className="extra">
                  Grille
                </th>
                <th scope="col">Tours</th>
                <th scope="col">Temps</th>
                <th scope="col">Écart</th>
                <th scope="col">Meilleur tour</th>
                <th scope="col">Statut</th>
              </tr>
            </thead>
            <tbody>
              {outcome.lines.map((line) => (
                <tr
                  key={line.id}
                  data-car={line.id}
                  className={line.car === ui.car ? 'on' : undefined}
                >
                  <td {...cell('position')}>{line.position}</td>
                  <td className="num">
                    <button
                      type="button"
                      disabled={line.car < 0}
                      aria-pressed={line.car === ui.car}
                      aria-label={`Sélectionner la voiture n° ${line.number}`}
                      onClick={() => dispatch({ type: 'car', car: line.car })}
                    >
                      <Shape model={line.model} />
                      <b {...cell('number')}>{line.number}</b>
                    </button>
                  </td>
                  <td className="text" {...cell('driver')}>
                    {line.driver}
                  </td>
                  <td className="text extra">{line.vehicle}</td>
                  <td className="extra">{line.grid}</td>
                  <td {...cell('laps')}>{line.laps}</td>
                  <td {...cell('time')}>{line.time}</td>
                  <td {...cell('gap')}>{line.gap}</td>
                  <td {...cell('best')}>{line.best}</td>
                  <td className="text" {...cell('status')}>
                    {line.status}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </Scroller>
      </section>
      <section className="cell counts" aria-label="Statistiques">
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
      <section className="cell journal" aria-labelledby="wall-story">
        <h3 id="wall-story">Faits de course</h3>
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
