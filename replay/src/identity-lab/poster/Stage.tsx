import { useMemo } from 'react';
import { clockTime, fixed } from '../../data/text';
import { type Fact, modelsOf, outcomeOf, type Passage, PHASE, passageOf } from '../facts';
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
import { Mass, Ribbon, Split } from './Plots';
import { painter } from './painter';

export function Stage(props: StageProps) {
  const { ui } = props;
  return (
    <div className="bill">
      <div className="spine">
        <p className="brand">CHRONO</p>
        <p className="simulated">{SIMULATED}</p>
      </div>
      {ui.screen === 'course' && <RaceBill {...props} />}
      {ui.screen === 'depassement' && <PassBill {...props} />}
      {ui.screen === 'resultats' && <ResultBill {...props} />}
      <footer>
        <Transport {...props} icons={icons}>
          <Laps {...props} />
        </Transport>
      </footer>
    </div>
  );
}

/** One flat for each lap of the leader, light then dark: the race as a flag laid out. */
function Laps({ race }: StageProps) {
  const marks = useMemo(() => lapMarks(race), [race]);
  return (
    <svg className="laps" aria-hidden="true">
      {marks.map(({ lap, at }, rank) => {
        const from = rank ? marks[rank - 1].at : 0;
        return (
          <g key={lap} className={rank % 2 ? 'odd' : 'even'}>
            <rect x={`${100 * from}%`} y="0" width={`${100 * (at - from)}%`} height="100%" />
            <text x={`${50 * (at + from)}%`} y="50%" dy="5">
              {lap}
            </text>
          </g>
        );
      })}
    </svg>
  );
}

function Now({ race, clock }: StageProps) {
  return (
    <section className="moment" aria-label="Temps de course" data-over-map>
      <ClockText clock={clock} />
      <p>
        Tour <LapText race={race} clock={clock} />
      </p>
    </section>
  );
}

/** Colour of the model with its first letter: never the colour alone. */
function Chip({ model, name }: { model: number; name: string }) {
  return (
    <i className={`chip model-${model}`} title={name}>
      {name[0]}
    </i>
  );
}

// Screen A ----------------------------------------------------------------------------------------

function RaceBill(props: StageProps) {
  const { race } = props;
  return (
    <div className="race">
      <Now {...props} />
      <Star {...props} />
      <section className="map" aria-label="Circuit">
        <CircuitMap {...props} painter={painter} />
        <ul className="key" aria-label="Modèles" data-over-map>
          {modelsOf(race).map(({ id, name }, model) => (
            <li key={id}>
              <Chip model={model} name={name} /> {name}
            </li>
          ))}
        </ul>
      </section>
      <News {...props} />
      <Order {...props} />
    </div>
  );
}

function Star(props: StageProps) {
  const { race, clock, ui } = props;
  const { who, now, own, last, best } = useSelected(race, clock, ui.car);
  return (
    <section className="star" aria-label="Voiture sélectionnée" data-testid="lab-car">
      <b key={who.car} className="giant" {...cell('number')}>
        {who.number}
      </b>
      <p className="name">
        <span {...cell('driver')}>{who.driver}</span>
        <small {...cell('vehicle')}>{who.vehicle}</small>
      </p>
      <p className={`state ${now?.code ?? 'gone'}`} {...cell('state')}>
        {now?.state ?? own?.status}
      </p>
      <p className="speed">
        <span {...cell('speed')}>{now ? fixed(now.speed, 1) : '–'}</span>
        <small>km/h</small>
      </p>
      <dl>
        <div>
          <dt>Position</dt>
          <dd {...cell('position')}>{own?.position}</dd>
        </div>
        <div>
          <dt>Tour</dt>
          <dd {...cell('lap')}>{now?.lap ?? '–'}</dd>
        </div>
        <div>
          <dt>m/s²</dt>
          <dd {...cell('acceleration')}>{now ? fixed(now.acceleration, 1) : '–'}</dd>
        </div>
        <div className="wide">
          <dt>Dernier tour</dt>
          <dd {...cell('last')}>{last}</dd>
        </div>
        <div className="wide">
          <dt>Meilleur tour</dt>
          <dd {...cell('best')}>{best}</dd>
        </div>
      </dl>
      <ViewButton {...props} icons={icons} />
    </section>
  );
}

function News(props: StageProps) {
  const facts = useFacts(props.race, props.clock);
  return (
    <section className="news" aria-labelledby="poster-news">
      <h3 id="poster-news" className="hidden">
        Événements
      </h3>
      <Stories {...props} facts={facts} testid="lab-facts" />
    </section>
  );
}

function Stories({
  facts,
  testid,
  ...props
}: StageProps & { facts: readonly Fact[]; testid: string }) {
  return (
    <ol data-testid={testid}>
      {facts.map((fact) => (
        <li key={fact.id} className={fact.type}>
          <button
            type="button"
            aria-pressed={fact.id === props.ui.event}
            onClick={() => openFact(props, fact)}
          >
            <time>{clockTime(fact.time)}</time>
            <Icon set={icons} name={iconOf(fact.type)} />
            <span {...cell('fact')}>{fact.text}</span>
          </button>
        </li>
      ))}
    </ol>
  );
}

/** Three flats for the first three cars, then a table that stays a table. */
function Order({ race, clock, ui, dispatch }: StageProps) {
  const rows = useRows(race, clock);
  return (
    <section className="order" aria-labelledby="poster-order">
      <h3 id="poster-order">Classement</h3>
      <table>
        <thead className="hidden">
          <tr>
            <th scope="col">Position</th>
            <th scope="col">Voiture</th>
            <th scope="col">Pilote</th>
            <th scope="col">Écart au meneur</th>
            <th scope="col">Statut</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr
              key={row.id}
              data-car={row.id}
              className={`${row.car === ui.car ? 'on' : ''} ${row.position <= 3 ? `top p${row.position}` : ''}`}
            >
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
              <td className="who">
                <Chip model={row.model} name={row.vehicle} />{' '}
                <span {...cell('driver')}>{row.driver}</span>
              </td>
              <td className="gap" {...cell('gap')}>
                {row.gap}
              </td>
              <td className={row.running ? 'hidden' : 'over'} {...cell('status')}>
                {row.status}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}

// Screen B ----------------------------------------------------------------------------------------

function PassBill(props: StageProps) {
  const { race, clock, ui } = props;
  const { attempt } = ui;
  const duel = useDuel(race, attempt);
  const passage = useMemo(() => (attempt ? passageOf(race, attempt) : null), [race, attempt]);
  if (!attempt || !passage) return <p>Aucune tentative dans cette course.</p>;
  const plot = { duel, passage, clock };
  return (
    <div className="pass">
      <Split {...plot} />
      <section className="map" aria-label="Circuit">
        <CircuitMap {...props} painter={painter} duel />
        <ViewButton {...props} icons={icons} duel />
      </section>
      <section className="path" aria-labelledby="poster-path">
        <h3 id="poster-path">Trajectoires, piste dépliée</h3>
        <Ribbon {...plot} />
      </section>
      <section className="lead" aria-labelledby="poster-lead">
        <h3 id="poster-lead">Écart, seconde après seconde</h3>
        <Mass {...plot} />
      </section>
      <aside>
        <Now {...props} />
        <AttemptPicker {...props} icons={icons} />
        <Account {...props} passage={passage} />
      </aside>
    </div>
  );
}

function Account({ race, clock, passage }: StageProps & { passage: Passage }) {
  const phase = usePhase(passage, clock);
  const [a, b] = [
    useMeasure(race, clock, passage.attacker.car),
    useMeasure(race, clock, passage.target.car),
  ];
  return (
    <>
      <p className={`phase ${phase}`} {...cell('phase')}>
        {PHASE[phase]}
      </p>
      <table className="speeds">
        <caption>Vitesses, km/h</caption>
        <thead>
          <tr>
            <td />
            <th scope="col" className="attacker">
              n° {passage.attacker.number}
            </th>
            <th scope="col" className="target">
              n° {passage.target.number}
            </th>
          </tr>
        </thead>
        <tbody>
          <tr>
            <th scope="row">Maintenant</th>
            <td>{a ? fixed(a.speed, 1) : '–'}</td>
            <td>{b ? fixed(b.speed, 1) : '–'}</td>
          </tr>
          <tr>
            <th scope="row">À la décision</th>
            <td {...cell('attacker-speed')}>{fixed(passage.attackerSpeed, 1)}</td>
            <td {...cell('target-speed')}>{fixed(passage.targetSpeed, 1)}</td>
          </tr>
        </tbody>
      </table>
      <dl className="account">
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
        <div className="wide">
          <dt>Manœuvre</dt>
          <dd {...cell('manoeuvre')}>
            {passage.side}, {passage.kind}, {passage.corner}
          </dd>
        </div>
        <div className="wide">
          <dt>Issue</dt>
          <dd {...cell('outcome')}>
            <Icon set={icons} name={passage.success ? 'overtake' : 'overtake_failed'} />{' '}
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
    </>
  );
}

// Screen C ----------------------------------------------------------------------------------------

function ResultBill(props: StageProps) {
  const { race, ui, dispatch } = props;
  const outcome = useMemo(() => outcomeOf(race), [race]);
  const { winner, lines } = outcome;
  return (
    <div className="results">
      <section className="champion" aria-labelledby="poster-winner">
        {winner && <b {...cell('winner')}>{winner.number}</b>}
        <div>
          <h3 id="poster-winner">Vainqueur</h3>
          {winner ? (
            <>
              <p>
                {winner.driver} <small>{winner.vehicle}</small>
              </p>
              <time {...cell('winner-time')}>{winner.time}</time>
            </>
          ) : (
            <p>Aucune voiture à l’arrivée</p>
          )}
        </div>
      </section>
      <section className="podium" aria-label="Deuxième et troisième">
        {lines.slice(1, 3).map((line) => (
          <p key={line.id}>
            <small>{line.position}e</small>
            <b>{line.number}</b>
            <span>
              {line.driver}
              <small>{line.gap} s</small>
            </span>
          </p>
        ))}
      </section>
      <section className="counts" aria-label="Statistiques">
        <dl>
          {outcome.figures.map(({ key, label, value, detail }) => (
            <div key={key} className={key}>
              <dt>{label}</dt>
              <dd>
                <b {...cell(`figure-${key}`)}>{value}</b>
                <small>{detail}</small>
              </dd>
            </div>
          ))}
        </dl>
      </section>
      <section className="news" aria-labelledby="poster-story">
        <h3 id="poster-story">Faits de course</h3>
        <Stories {...props} facts={outcome.story} testid="lab-story" />
      </section>
      <section className="final" aria-labelledby="poster-final">
        <div className="over-table">
          <h3 id="poster-final">Classement final</h3>
          <Now {...props} />
        </div>
        <Scroller className="scroll" label="Tableau du classement final">
          <table data-testid="lab-final">
            <thead>
              <tr>
                <th scope="col">Pl.</th>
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
                <tr
                  key={line.id}
                  data-car={line.id}
                  className={line.car === ui.car ? 'on' : undefined}
                >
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
                    <Chip model={line.model} name={line.vehicle} />{' '}
                    <span {...cell('driver')}>{line.driver}</span>
                  </td>
                  <td {...cell('laps')}>{line.laps}</td>
                  <td {...cell('time')}>{line.time}</td>
                  <td {...cell('gap')}>{line.gap}</td>
                  <td {...cell('best')}>{line.best}</td>
                  <td className="who" {...cell('status')}>
                    {line.status}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </Scroller>
      </section>
    </div>
  );
}
