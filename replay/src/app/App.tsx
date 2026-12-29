import { Component, type ReactNode, useCallback, useEffect, useRef, useState } from 'react';
import { DataError } from '../data/check';
import type { Manifest } from '../data/format';
import { checkFiles, openManifest, openRace, type Race } from '../data/race';
import { SiteSource, type Source } from '../data/source';
import { type Demo, Home, listDemos } from './Home';
import { RaceScreen } from './RaceScreen';
import { Summary } from './Summary';

type Screen =
  | { name: 'home' }
  | { name: 'summary'; label: string; source: Source; manifest: Manifest }
  | { name: 'race'; race: Race; start: number };

const messageOf = (error: unknown): string =>
  error instanceof DataError
    ? error.message
    : `Erreur inattendue du lecteur : ${error instanceof Error ? error.message : String(error)}`;

export function App() {
  const [screen, setScreen] = useState<Screen>({ name: 'home' });
  const [busy, setBusy] = useState('');
  const [error, setError] = useState('');
  const [address] = useState(() => new URLSearchParams(window.location.search));

  /** Run a loading. Whatever fails, the user stays where he was, with the reason. */
  const run = useCallback(async (label: string, work: () => Promise<Screen>) => {
    setBusy(label);
    setError('');
    try {
      setScreen(await work());
    } catch (reason) {
      setError(messageOf(reason));
    } finally {
      setBusy('');
    }
  }, []);

  const openDemo = useCallback(
    (demo: Pick<Demo, 'id' | 'name'>, start = 0) =>
      run(`Chargement de « ${demo.name} »…`, async () => {
        const source = new SiteSource(`demos/${demo.id}`);
        const manifest = await openManifest(source);
        return { name: 'race', race: await openRace(source, manifest), start };
      }),
    [run],
  );

  // An address may name a race that comes with the site, and a time: ?course=sprint&t=66
  const asked = useRef(false);
  useEffect(() => {
    const id = address.get('course');
    if (!id || asked.current) return;
    asked.current = true;
    listDemos().then(
      (demos) => {
        const demo = demos.find((item) => item.id === id);
        if (demo) openDemo(demo, Number(address.get('t')) || 0);
        else setError(`Aucune course fournie ne s’appelle « ${id} ».`);
      },
      (reason) => setError(messageOf(reason)),
    );
  }, [address, openDemo]);

  return (
    <Guard>
      {screen.name === 'home' && (
        <Home
          busy={busy !== ''}
          error={error}
          onDemo={(demo) => openDemo(demo)}
          onImport={(label, open) =>
            run(`Contrôle de « ${label} »…`, async () => {
              const source = await open();
              const manifest = await openManifest(source);
              await checkFiles(source, manifest);
              return { name: 'summary', label, source, manifest };
            })
          }
        />
      )}
      {screen.name === 'summary' && (
        <>
          {error && (
            <p className="error banner" role="alert">
              {error}
            </p>
          )}
          <Summary
            label={screen.label}
            manifest={screen.manifest}
            busy={busy !== ''}
            onOpen={() =>
              run('Chargement de la course…', async () => ({
                name: 'race',
                race: await openRace(screen.source, screen.manifest),
                start: 0,
              }))
            }
            onCancel={() => {
              setError('');
              setScreen({ name: 'home' });
            }}
          />
        </>
      )}
      {screen.name === 'race' && (
        <RaceScreen
          race={screen.race}
          start={screen.start}
          measured={address.has('mesures')}
          onLeave={() => setScreen({ name: 'home' })}
        />
      )}
      {busy && (
        <p className="busy" role="status">
          {busy}
        </p>
      )}
    </Guard>
  );
}

/** Says that the viewer has failed, instead of leaving an empty page. */
class Guard extends Component<{ children: ReactNode }, { message: string }> {
  override state = { message: '' };

  static getDerivedStateFromError(error: unknown) {
    return { message: messageOf(error) };
  }

  override render() {
    if (!this.state.message) return this.props.children;
    return (
      <main className="home">
        <h1>Le lecteur s’est arrêté</h1>
        <p className="error" role="alert">
          {this.state.message}
        </p>
        <button type="button" onClick={() => window.location.reload()}>
          Recharger la page
        </button>
      </main>
    );
  }
}
