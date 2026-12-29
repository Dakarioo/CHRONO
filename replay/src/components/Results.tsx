import type { Dispatch } from '../app/state';
import type { Race } from '../data/race';
import { carNamed } from '../data/race';
import { clockTime, fixed, laps, lapTime, STATUS, word } from '../data/text';
import { tell } from '../events/describe';
import type { Clock } from '../playback/clock';
import { CarBadge } from './CarBadge';
import { WideTable } from './WideTable';

/** Physical model whose comparison with a measured car is reported below. */
const COMPARED_MODEL = '2.0.0';

/** Events that make the story of the race, the unfavourable ones included. */
const MAIN = new Set(['retirement', 'off_track', 'contact', 'safety', 'best_lap', 'finish']);

interface Props {
  race: Race;
  clock: Clock;
  dispatch: Dispatch;
  colours: Map<string, string>;
}

export function Results({ race, clock, dispatch, colours }: Props) {
  const { classification, statistics } = race.result;
  const { manifest, file } = race;
  const [winner] = classification;
  const won = winner.position === 1;
  const attempts = Object.values(statistics.attempts).reduce((a, b) => a + b, 0);
  const fastest = classification
    .filter((line) => line.best_lap_s !== null)
    .sort((a, b) => (a.best_lap_s ?? 0) - (b.best_lap_s ?? 0))[0];
  const main = race.events.filter(
    (event) => MAIN.has(event.type) || (event.type === 'position_change' && event.data.to === 1),
  );
  const { slipstream, overtaking } = file.settings;
  const figures: [string, string, string][] = [
    [
      'Vainqueur',
      won ? `n° ${winner.number}` : 'Aucun',
      won ? `${lapTime(winner.total_time_s)}, ${laps(winner.laps)}` : 'aucune voiture à l’arrivée',
    ],
    [
      'Meilleur tour',
      lapTime(fastest?.best_lap_s ?? null),
      fastest ? `n° ${fastest.number}, tour ${fastest.best_lap}` : '',
    ],
    [
      'Dépassements',
      `${statistics.attempts.success ?? 0} sur ${attempts}`,
      `tentatives, dont ${statistics.lapping_attempts} sur des attardés`,
    ],
    ['Abandons', String(statistics.retired), `${statistics.starters} voitures au départ`],
    ['Sorties de piste', String(statistics.off_track), 'signalées par le moteur'],
    [
      'Contacts',
      String(statistics.contacts),
      statistics.closest_m === null ? '' : `${fixed(statistics.closest_m, 2)} m au plus près`,
    ],
  ];
  return (
    <section className="results" aria-labelledby="results-title">
      <header>
        <h2 id="results-title">Résultat de la course</h2>
        <button type="button" onClick={() => dispatch({ type: 'results', on: false })}>
          Revenir à la course
        </button>
      </header>
      <dl className="figures">
        {figures.map(([label, value, detail]) => (
          <div key={label}>
            <dt>{label}</dt>
            <dd>
              {value}
              <small>{detail}</small>
            </dd>
          </div>
        ))}
      </dl>
      <WideTable label="Tableau du classement final">
        <table data-testid="final">
          <thead>
            <tr>
              <th scope="col">Pos.</th>
              <th scope="col">N°</th>
              <th scope="col">Pilote</th>
              <th scope="col">Véhicule</th>
              <th scope="col" className="right">
                Grille
              </th>
              <th scope="col" className="right">
                Tours
              </th>
              <th scope="col" className="right">
                Temps
              </th>
              <th scope="col" className="right">
                Écart
              </th>
              <th scope="col" className="right">
                Meilleur tour
              </th>
              <th scope="col" className="right">
                Dépassements
              </th>
              <th scope="col" className="right">
                Attardés doublés
              </th>
              <th scope="col">Statut</th>
            </tr>
          </thead>
          <tbody>
            {classification.map((line) => {
              const car = carNamed(race, line.car);
              const gap =
                line.position === 1
                  ? ''
                  : line.gap_s !== null
                    ? `+${fixed(line.gap_s, 3)}`
                    : line.total_time_s !== null
                      ? `+${laps(line.laps_down)}`
                      : '–';
              return (
                <tr key={line.car} data-car={line.car}>
                  <td className="position">{line.position ?? '–'}</td>
                  <td>
                    <CarBadge car={car} colour={colours.get(car.vehicle.id) ?? ''} />
                  </td>
                  <td>{car.driver.name}</td>
                  <td>{car.vehicle.name}</td>
                  <td className="right">{line.grid ?? '–'}</td>
                  <td className="right">{line.laps}</td>
                  <td className="right">{lapTime(line.total_time_s)}</td>
                  <td className="right">{gap}</td>
                  <td className="right">
                    {lapTime(line.best_lap_s)}
                    {line.best_lap !== null && <small> tour {line.best_lap}</small>}
                  </td>
                  <td className="right">{line.overtakes}</td>
                  <td className="right">{line.lapped_cars_passed}</td>
                  <td>{word(STATUS, line.status)}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </WideTable>
      <div className="columns">
        <section aria-labelledby="main-title">
          <h3 id="main-title">Événements principaux</h3>
          <ul className="events">
            {main.map((event) => (
              <li key={event.id}>
                <button
                  type="button"
                  onClick={() => {
                    clock.seek(event.time_s);
                    dispatch({ type: 'results', on: false });
                  }}
                >
                  <time>{clockTime(event.time_s)}</time>
                  <span>{tell(race, event)}</span>
                </button>
              </li>
            ))}
          </ul>
        </section>
        <section aria-labelledby="reading-title">
          <h3 id="reading-title">Comment lire ces résultats</h3>
          <dl className="reading">
            <dt>Simulation</dt>
            <dd>
              Les positions et les événements viennent du moteur CHRONO{' '}
              {manifest.race.chrono_version}. Ce lecteur n’en calcule aucun.
            </dd>
            <dt>Résultat calculé</dt>
            <dd>
              Classement, temps et écarts sont ceux que le moteur a enregistrés. La même course,
              refaite sur la même machine, donne la même empreinte.
            </dd>
            <dt>Hypothèse physique</dt>
            <dd>
              Voitures, pilotes et circuit sont fictifs.{' '}
              {slipstream.enabled
                ? `L’aspiration enlève au plus ${fixed(100 * slipstream.reduction, 0)} % de la traînée : ce réglage est choisi à la main. `
                : 'L’aspiration est désactivée. '}
              {overtaking
                ? 'La voiture attaquée ne se défend pas, donc doubler est trop facile. '
                : 'Les dépassements sont interdits dans cette course. '}
              Ni pneus, ni carburant, ni arrêt au stand.
            </dd>
            <dt>Validation expérimentale</dt>
            <dd>
              Aucune course réelle n’a servi de comparaison.{' '}
              {manifest.race.physics_model_version === COMPARED_MODEL &&
                'Face aux mesures d’une vraie voiture, le moteur est 6,9 % trop rapide et respecte un critère sur six. '}
              <strong>Cette course ne prédit aucune course réelle.</strong>
            </dd>
          </dl>
          <h3>Moteur</h3>
          <dl className="reading">
            <dt>Modèles</dt>
            <dd>
              course {manifest.race.race_model_version}, physique{' '}
              {manifest.race.physics_model_version}
            </dd>
            <dt>Course</dt>
            <dd>
              <code>{manifest.race.race_id}</code>, graine {manifest.race.seed}
            </dd>
            <dt>Empreinte du résultat</dt>
            <dd>
              <code>{manifest.race.digest}</code>
            </dd>
            <dt>Enregistrement</dt>
            <dd>
              positions toutes les {fixed(manifest.race.sampling_s, 2)} s, classement toutes les{' '}
              {fixed(manifest.race.history_s, 1)} s, calcul toutes les{' '}
              {fixed(manifest.race.time_step_s, 3)} s
            </dd>
          </dl>
        </section>
      </div>
    </section>
  );
}
