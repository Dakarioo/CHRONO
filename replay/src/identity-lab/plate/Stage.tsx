import { type ReactNode, useMemo } from 'react';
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
import { useFacts, useMeasure, usePhase, useRows, useSelected, useSeries } from '../kit/hooks';
import { Icon, iconOf } from '../kit/icons';
import { lapMarks } from '../kit/marks';
import { Scroller } from '../kit/Scroller';
import type { StageProps } from '../kit/stage';
import { Trace } from '../kit/Trace';
import { useDuel } from '../kit/trajectories';
import { Flat, GapFigure, Places, paperTrace } from './Figures';
import { icons } from './icons';
import { letterOf } from './letters';
import { painter } from './painter';

export function Stage(props: StageProps) {
  const { ui } = props;
  return (
    <div className="sheet">
      <div className="frame">
        {ui.screen === 'course' && <RaceSheet {...props} />}
        {ui.screen === 'depassement' && <PassSheet {...props} />}
        {ui.screen === 'resultats' && <ResultSheet {...props} />}
        <footer>
          <Transport {...props} icons={icons}>
            <Laps {...props} />
          </Transport>
        </footer>
      </div>
    </div>
  );
}

function Laps({ race }: StageProps) {
  const marks = useMemo(() => lapMarks(race), [race]);
  return (
    <svg className="laps" aria-hidden="true">
      {marks.map(({ lap, at }) => (
        <g key={lap}>
          <rect x={`${100 * at}%`} y="12" width="1" height="12" />
          <text x={`${100 * at}%`} y="9">
            {lap}
          </text>
        </g>
      ))}
    </svg>
  );
}

function Caption({ id, label, children }: { id?: string; label: string; children: ReactNode }) {
  return (
    <h3 id={id}>
      <b>{label}</b> {children}
    </h3>
  );
}

/** The box at the bottom right of a drawing: what it is, of what, by what, and when. */
function TitleBlock({ race, clock }: StageProps) {
  const { race: source, chrono_version } = race.manifest;
  return (
    <section className="block" aria-label="Cartouche">
      <p className="brand">
        CHRONO <small>{SIMULATED}</small>
      </p>
      <p className="turn">
        <small>Tour</small> <LapText race={race} clock={clock} />
      </p>
      <p className="instant">
        <small>Instant</small> <ClockText clock={clock} />
      </p>
      <dl>
        <div>
          <dt>Circuit</dt>
          <dd>
            {race.track.name}, {fixed(race.track.length_m, 0)} m
          </dd>
        </div>
        <div>
          <dt>Empreinte</dt>
          <dd>
            <code>{source.digest}</code>
          </dd>
        </div>
        <div>
          <dt>Moteur</dt>
          <dd>
            <code>{chrono_version}</code>
          </dd>
        </div>
      </dl>
    </section>
  );
}

function Model({ model }: { model: number }) {
  return (
    <svg className="model" viewBox="-6 -6 12 12" aria-hidden="true">
      <circle r="4.500" className={`fill-${model}`} />
      {model === 2 && <path d="M-4.500 0a4.500 4.500 0 0 0 9 0z" />}
    </svg>
  );
}

// Screen A ----------------------------------------------------------------------------------------

function RaceSheet(props: StageProps) {
  const { race } = props;
  return (
    <div className="race">
      <figure className="drawing">
        <CircuitMap {...props} painter={painter} />
        <figcaption>
          <b>Fig. 1.</b> Circuit {race.track.name} vu de dessus. Rayons et cotes en mètres. Flèche :
          sens de la course.
        </figcaption>
        <ViewButton {...props} icons={icons} />
      </figure>
      <CarSheet {...props} />
      <Annotations {...props} />
      <Nomenclature {...props} />
      <TitleBlock {...props} />
    </div>
  );
}

function Nomenclature({ race, clock, ui, dispatch }: StageProps) {
  const rows = useRows(race, clock);
  return (
    <section className="order" aria-labelledby="plate-order">
      <Caption id="plate-order" label="Tableau 1.">
        Classement à cet instant, écarts en secondes.
      </Caption>
      <table>
        <thead>
          <tr>
            <th scope="col">Place</th>
            <th scope="col">Repère</th>
            <th scope="col">Pilote</th>
            <th scope="col">Tours</th>
            <th scope="col">Écart</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.id} data-car={row.id} className={row.car === ui.car ? 'on' : undefined}>
              <td className="figure" {...cell('position')}>
                {row.position}
              </td>
              <td className="num">
                <button
                  type="button"
                  aria-pressed={row.car === ui.car}
                  aria-label={`Sélectionner la voiture n° ${row.number}`}
                  onClick={() => dispatch({ type: 'car', car: row.car })}
                >
                  <Model model={row.model} />
                  <b {...cell('number')}>{row.number}</b>
                </button>
              </td>
              <td className="who">
                <span {...cell('driver')}>{row.driver}</span>{' '}
                <em className={row.running ? 'hidden' : undefined} {...cell('status')}>
                  {row.status}
                </em>
              </td>
              <td className="figure">{row.laps}</td>
              <td className="figure" {...cell('gap')}>
                {row.gap}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <ul className="key" aria-label="Modèles">
        {modelsOf(race).map(({ id, name }, model) => (
          <li key={id}>
            <Model model={model} /> {name}
          </li>
        ))}
      </ul>
    </section>
  );
}

function CarSheet({ race, clock, ui }: StageProps) {
  const { who, now, own, last, best } = useSelected(race, clock, ui.car);
  const series = useSeries(race, ui.car);
  return (
    <section className="car" aria-labelledby="plate-car" data-testid="lab-car">
      <Caption id="plate-car" label="Fig. 2.">
        Voiture <span {...cell('number')}>{who.number}</span>,{' '}
        <span {...cell('driver')}>{who.driver}</span>,{' '}
        <span {...cell('vehicle')}>{who.vehicle}</span>. Vitesse en km/h.
      </Caption>
      <div className="columns">
        <dl>
          <div className="main">
            <dt>Vitesse</dt>
            <dd>
              <span {...cell('speed')}>{now ? fixed(now.speed, 1) : '–'}</span> <small>km/h</small>
            </dd>
          </div>
          <div>
            <dt>Accélération</dt>
            <dd>
              <span {...cell('acceleration')}>{now ? fixed(now.acceleration, 1) : '–'}</span>{' '}
              <small>m/s²</small>
            </dd>
          </div>
          <div>
            <dt>Place, tour</dt>
            <dd>
              <span {...cell('position')}>{own?.position}</span>,{' '}
              <span {...cell('lap')}>{now?.lap ?? '–'}</span>
            </dd>
          </div>
          <div>
            <dt>Dernier tour</dt>
            <dd {...cell('last')}>{last}</dd>
          </div>
          <div>
            <dt>Meilleur</dt>
            <dd {...cell('best')}>{best}</dd>
          </div>
          <div>
            <dt>État</dt>
            <dd className="words" {...cell('state')}>
              {now?.state ?? own?.status}
            </dd>
          </div>
        </dl>
        <Trace
          clock={clock}
          series={series}
          span={60}
          paint={paperTrace}
          label={`Vitesse de la voiture n° ${who.number}, 60 dernières secondes`}
        />
      </div>
    </section>
  );
}

function List({
  facts,
  testid,
  ...props
}: StageProps & { facts: readonly Fact[]; testid: string }) {
  const { race, ui } = props;
  const lettered = testid === 'lab-facts';
  return (
    <ol data-testid={testid}>
      {facts.map((fact) => (
        <li key={fact.id} className={fact.type}>
          <button
            type="button"
            aria-pressed={fact.id === ui.event}
            onClick={() => openFact(props, fact)}
          >
            {lettered ? (
              <i className="letter">{letterOf(race, fact.id)}</i>
            ) : (
              <Icon set={icons} name={iconOf(fact.type)} />
            )}
            <time>{clockTime(fact.time)}</time>
            <span {...cell('fact')}>{fact.text}</span>
          </button>
        </li>
      ))}
    </ol>
  );
}

function Annotations(props: StageProps) {
  const facts = useFacts(props.race, props.clock);
  return (
    <section className="notes" aria-labelledby="plate-notes">
      <Caption id="plate-notes" label="Notes.">
        Les lettres renvoient à la figure 1.
      </Caption>
      <List {...props} facts={facts} testid="lab-facts" />
    </section>
  );
}

// Screen B ----------------------------------------------------------------------------------------

function PassSheet(props: StageProps) {
  const { race, clock, ui } = props;
  const { attempt } = ui;
  const duel = useDuel(race, attempt);
  const passage = useMemo(() => (attempt ? passageOf(race, attempt) : null), [race, attempt]);
  if (!attempt || !passage) return <p>Aucune tentative dans cette course.</p>;
  const figure = { race, duel, passage, clock };
  return (
    <div className="pass">
      <section className="developed" aria-labelledby="plate-flat">
        <Caption id="plate-flat" label="Fig. 1.">
          Trajectoires des deux voitures, piste dépliée. Écart de centre à centre.
        </Caption>
        <Flat {...figure} />
      </section>
      <figure className="drawing">
        <CircuitMap {...props} painter={painter} duel />
        <figcaption>
          <b>Fig. 2.</b> Vue de dessus, orientée dans le sens de la course.
        </figcaption>
        <ViewButton {...props} icons={icons} duel />
      </figure>
      <section className="curve" aria-labelledby="plate-gap">
        <Caption id="plate-gap" label="Fig. 3.">
          Écart au fil du temps. Traits : décision, à hauteur, issue.
        </Caption>
        <GapFigure {...figure} />
      </section>
      <section className="account" aria-label="Tentative">
        <AttemptPicker {...props} icons={icons} />
        <Compared {...props} passage={passage} />
      </section>
      <TitleBlock {...props} />
    </div>
  );
}

function Compared({ race, clock, passage }: StageProps & { passage: Passage }) {
  const { attacker, target } = passage;
  const phase = usePhase(passage, clock);
  const [a, b] = [useMeasure(race, clock, attacker.car), useMeasure(race, clock, target.car)];
  return (
    <>
      <p className={`phase ${phase}`} {...cell('phase')}>
        {PHASE[phase]}
      </p>
      <table className="compared">
        <caption>
          <b>Tableau 1.</b> Les deux voitures, vitesses en km/h.
        </caption>
        <thead>
          <tr>
            <td />
            <th scope="col" className="attacker">
              N° <b {...cell('attacker')}>{attacker.number}</b>
              <small>
                {attacker.driver}, {attacker.vehicle}
              </small>
            </th>
            <th scope="col" className="target">
              N° <b {...cell('target')}>{target.number}</b>
              <small>
                {target.driver}, {target.vehicle}
              </small>
            </th>
          </tr>
        </thead>
        <tbody>
          <tr>
            <th scope="row">Rôle</th>
            <td className="words">attaque</td>
            <td className="words">est attaquée</td>
          </tr>
          <tr>
            <th scope="row">Vitesse</th>
            <td>{a ? fixed(a.speed, 1) : '–'}</td>
            <td>{b ? fixed(b.speed, 1) : '–'}</td>
          </tr>
          <tr>
            <th scope="row">À la décision</th>
            <td {...cell('attacker-speed')}>{fixed(passage.attackerSpeed, 1)}</td>
            <td {...cell('target-speed')}>{fixed(passage.targetSpeed, 1)}</td>
          </tr>
          <tr>
            <th scope="row">Place</th>
            <td>{a?.position ?? '–'}</td>
            <td>{b?.position ?? '–'}</td>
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
        <div className="words">
          <dt>Manœuvre</dt>
          <dd {...cell('manoeuvre')}>
            {passage.side}, {passage.kind}, {passage.corner}
          </dd>
        </div>
        <div className={passage.success ? 'words good' : 'words bad'}>
          <dt>Issue</dt>
          <dd {...cell('outcome')}>
            <Icon set={icons} name={passage.success ? 'overtake' : 'overtake_failed'} />{' '}
            {passage.outcome}, {passage.reason}
          </dd>
        </div>
        {passage.lapping && (
          <div className="words">
            <dt>Enjeu</dt>
            <dd>attardé, aucune place en jeu</dd>
          </div>
        )}
      </dl>
    </>
  );
}

// Screen C ----------------------------------------------------------------------------------------

function ResultSheet(props: StageProps) {
  const { race, ui, dispatch } = props;
  const outcome = useMemo(() => outcomeOf(race), [race]);
  const { winner, lines } = outcome;
  return (
    <div className="results">
      <section className="final" aria-labelledby="plate-final">
        <div className="captions">
          <Caption label="Fig. 1.">Place au fil des tours du vainqueur.</Caption>
          <Caption id="plate-final" label="Tableau 1.">
            Classement final. Temps et écarts en secondes.
          </Caption>
        </div>
        <Scroller className="joined" label="Tableau du classement final">
          <Places race={race} lines={lines} selected={ui.car} />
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
                  <td className="figure" {...cell('position')}>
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
                      <Model model={line.model} />
                      <b {...cell('number')}>{line.number}</b>
                    </button>
                  </td>
                  <td className="who" {...cell('driver')}>
                    {line.driver}
                  </td>
                  <td className="figure" {...cell('laps')}>
                    {line.laps}
                  </td>
                  <td className="figure" {...cell('time')}>
                    {line.time}
                  </td>
                  <td className="figure" {...cell('gap')}>
                    {line.gap}
                  </td>
                  <td className="figure" {...cell('best')}>
                    {line.best}
                  </td>
                  <td className="who" {...cell('status')}>
                    {line.status}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </Scroller>
      </section>
      <section className="abstract" aria-labelledby="plate-winner">
        <h3 id="plate-winner">Résultat</h3>
        {winner ? (
          <p>
            Victoire du n° <b {...cell('winner')}>{winner.number}</b>, {winner.driver} sur{' '}
            {winner.vehicle}, en <b {...cell('winner-time')}>{winner.time}</b>.
          </p>
        ) : (
          <p>Aucune voiture à l’arrivée.</p>
        )}
      </section>
      <section className="counts" aria-labelledby="plate-counts">
        <Caption id="plate-counts" label="Tableau 2.">
          Statistiques de la course.
        </Caption>
        <dl>
          {outcome.figures.map(({ key, label, value, detail }) => (
            <div key={key}>
              <dt>{label}</dt>
              <dd>
                <b {...cell(`figure-${key}`)}>{value}</b> <small>{detail}</small>
              </dd>
            </div>
          ))}
        </dl>
      </section>
      <section className="notes" aria-labelledby="plate-story">
        <Caption id="plate-story" label="Notes.">
          Faits de course.
        </Caption>
        <List {...props} facts={outcome.story} testid="lab-story" />
      </section>
      <TitleBlock {...props} />
    </div>
  );
}
