import type { Manifest } from '../data/format';
import { entriesOf } from '../data/format';
import { canHash } from '../data/source';
import { clockTime, fixed, laps } from '../data/text';

interface Props {
  label: string;
  manifest: Manifest;
  busy: boolean;
  onOpen: () => void;
  onCancel: () => void;
}

/** What an imported package holds, once all its files have been read. */
export function Summary({ label, manifest, busy, onOpen, onCancel }: Props) {
  const { race, track, cars } = manifest;
  const entries = entriesOf(manifest);
  const absent = cars.filter((car) => !car.starts).length;
  const facts: [string, string][] = [
    ['Course', race.name || 'Sans nom'],
    ['Circuit', `${track.name}, ${fixed(track.length_m, 0)} m`],
    ['Voitures', `${cars.length} inscrites${absent ? `, dont ${absent} non-partante(s)` : ''}`],
    ['Distance', laps(race.laps)],
    ['Durée', clockTime(race.race_time_s)],
    ['Moteur', `CHRONO ${race.chrono_version}`],
    ['Identifiant', race.race_id],
    ['Empreinte du résultat', race.digest],
    [
      'Contrôle',
      `${entries.length} fichiers lus, ${fixed(entries.reduce((sum, entry) => sum + entry.bytes, 0) / 1e6, 2)} Mo, ${
        canHash() ? 'SHA-256 identiques' : 'tailles identiques (SHA-256 indisponible sans HTTPS)'
      }`,
    ],
  ];
  return (
    <main className="home">
      <h1>Paquet valide</h1>
      <p className="note">{label}</p>
      <dl className="panel reading" data-testid="summary">
        {facts.map(([name, value]) => (
          <div key={name}>
            <dt>{name}</dt>
            <dd>{value}</dd>
          </div>
        ))}
      </dl>
      <div className="buttons">
        <button type="button" className="main" disabled={busy} onClick={onOpen}>
          Charger la course
        </button>
        <button type="button" disabled={busy} onClick={onCancel}>
          Annuler
        </button>
      </div>
    </main>
  );
}
