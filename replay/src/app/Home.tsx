import { type ChangeEvent, type DragEvent, useEffect, useRef, useState } from 'react';
import { count, list, num, parseJson, type Read, record, str } from '../data/check';
import { archiveSource, folderSource, SiteSource, type Source } from '../data/source';
import { clockTime, fixed, laps } from '../data/text';

const readDemos = record({
  demos: list(
    record({
      id: str,
      name: str,
      description: str,
      track: str,
      cars: count,
      laps: count,
      race_time_s: num,
      bytes: count,
    }),
  ),
});
export type Demo = Read<typeof readDemos>['demos'][number];

export async function listDemos(): Promise<Demo[]> {
  const bytes = await new SiteSource('demos').read('index.json');
  return parseJson(bytes, 'demos/index.json', readDemos).demos;
}

interface Props {
  busy: boolean;
  error: string;
  onDemo: (demo: Demo) => void;
  /** A package given by the user, or why it cannot be read. */
  onImport: (label: string, open: () => Promise<Source>) => void;
}

export function Home({ busy, error, onDemo, onImport }: Props) {
  const [demos, setDemos] = useState<Demo[] | null>(null);
  const [missing, setMissing] = useState('');
  const [over, setOver] = useState(false);
  const folder = useRef<HTMLInputElement>(null);
  useEffect(() => {
    listDemos().then(setDemos, (reason) => setMissing(String(reason?.message ?? reason)));
  }, []);
  // React does not know this attribute as a property of the element in every browser.
  const folders = 'webkitdirectory' in HTMLInputElement.prototype;
  useEffect(() => {
    folder.current?.setAttribute('webkitdirectory', '');
  }, []);

  const receive = (files: readonly File[]) => {
    if (!files.length) return;
    const [first] = files;
    if (files.length === 1 && /\.zip$/i.test(first.name)) {
      onImport(first.name, () => archiveSource(first));
    } else {
      const label = first.webkitRelativePath.split('/')[0] || `${files.length} fichiers`;
      onImport(label, async () => folderSource(files));
    }
  };
  const chosen = (event: ChangeEvent<HTMLInputElement>) => {
    receive([...(event.target.files ?? [])]);
    // The same choice made again must be read again.
    event.target.value = '';
  };
  const dropped = (event: DragEvent) => {
    event.preventDefault();
    setOver(false);
    const entries = [...event.dataTransfer.items].map((item) => item.webkitGetAsEntry?.() ?? null);
    const directory = entries.find((entry) => entry?.isDirectory);
    if (directory) {
      onImport(directory.name, async () =>
        folderSource(await filesOf(directory as FileSystemDirectoryEntry)),
      );
    } else {
      receive([...event.dataTransfer.files]);
    }
  };
  return (
    <main className="home">
      <h1>CHRONO Replay</h1>
      <p>
        Revoir une course calculée par CHRONO, un moteur expérimental de simulation. Tout ce qui
        s’affiche vient des fichiers de la course : ce lecteur ne simule rien.
      </p>
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      <section aria-labelledby="demos-title">
        <h2 id="demos-title">Courses fournies</h2>
        {missing && <p className="error">Liste des courses indisponible. {missing}</p>}
        {!demos && !missing && <p className="note">Chargement de la liste…</p>}
        <ul className="demos">
          {demos?.map((demo) => (
            <li key={demo.id} className="panel">
              <h3>{demo.name}</h3>
              <p>{demo.description}</p>
              <p className="note">
                {demo.track}, {demo.cars} voitures, {laps(demo.laps)},{' '}
                {clockTime(demo.race_time_s, 0)}, {fixed(demo.bytes / 1e6, 1)} Mo
              </p>
              <button type="button" className="main" disabled={busy} onClick={() => onDemo(demo)}>
                Ouvrir <span className="hidden">{demo.name}</span>
              </button>
            </li>
          ))}
        </ul>
      </section>
      <section
        aria-labelledby="import-title"
        className={over ? 'panel import over' : 'panel import'}
        onDragOver={(event) => {
          event.preventDefault();
          setOver(true);
        }}
        onDragLeave={() => setOver(false)}
        onDrop={dropped}
      >
        <h2 id="import-title">Ouvrir ma course</h2>
        <p>
          Simulez une course, préparez son paquet, puis ouvrez-le ici. Les fichiers restent sur cet
          ordinateur.
        </p>
        <pre>
          <code>
            uv run chrono race run sprint -o outputs/sprint{'\n'}
            uv run chrono replay prepare outputs/sprint -o outputs/sprint.zip
          </code>
        </pre>
        <div className="buttons">
          <label className={busy ? 'button disabled' : 'button'}>
            Ouvrir une archive .zip
            <input type="file" accept=".zip" disabled={busy} onChange={chosen} />
          </label>
          <label className={busy ? 'button disabled' : 'button'}>
            {folders ? 'Ouvrir un dossier' : 'Ouvrir les fichiers d’un paquet'}
            <input ref={folder} type="file" multiple disabled={busy} onChange={chosen} />
          </label>
        </div>
        <p className="note">
          {folders
            ? 'Vous pouvez aussi déposer l’archive ou le dossier dans ce cadre.'
            : 'Ce navigateur n’ouvre pas les dossiers : utilisez l’archive .zip.'}
        </p>
      </section>
      <p className="note">
        Espace expérimental : <a href="./identity-lab.html">CHRONO / Identity Lab</a> compare quatre
        directions visuelles sur la même course. Aucune n’est retenue.
      </p>
    </main>
  );
}

/** Files of a dropped folder, with their paths in it. */
async function filesOf(directory: FileSystemDirectoryEntry): Promise<File[]> {
  const reader = directory.createReader();
  const files: File[] = [];
  for (;;) {
    // A folder is given in several parts: the last one is empty.
    const entries = await new Promise<FileSystemEntry[]>((resolve, reject) => {
      reader.readEntries(resolve, reject);
    });
    if (!entries.length) return files;
    for (const entry of entries) {
      if (entry.isDirectory) {
        files.push(...(await filesOf(entry as FileSystemDirectoryEntry)));
      } else {
        const file = await new Promise<File>((resolve, reject) => {
          (entry as FileSystemFileEntry).file(resolve, reject);
        });
        Object.defineProperty(file, 'webkitRelativePath', { value: entry.fullPath.slice(1) });
        files.push(file);
      }
    }
  }
}
