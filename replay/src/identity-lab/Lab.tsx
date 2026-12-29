import { type CSSProperties, useCallback, useEffect, useReducer, useRef, useState } from 'react';
import { DataError } from '../data/check';
import { openManifest, openRace, type Race } from '../data/race';
import { SiteSource } from '../data/source';
import { Clock } from '../playback/clock';
import { SHORTCUTS } from '../playback/shortcuts';
import { usePlayback } from '../playback/useClock';
import { DIRECTIONS, directionOf } from './directions';
import { attemptFor } from './facts';
import { LAB_SHORTCUTS, useLabShortcuts } from './shortcuts';
import { addressOf, readAddress, reduceLab, SCREENS, type ScreenId, WIDTHS } from './state';

/** The race of the laboratory. One only: no direction gets an easier one. */
export const LAB_RACE = 'full_race';

const messageOf = (error: unknown): string =>
  error instanceof DataError || error instanceof Error ? error.message : String(error);

export function Lab() {
  const [race, setRace] = useState<Race | null>(null);
  const [error, setError] = useState('');
  useEffect(() => {
    let wanted = true;
    const source = new SiteSource(`demos/${LAB_RACE}`);
    openManifest(source)
      .then((manifest) => openRace(source, manifest))
      .then(
        (opened) => wanted && setRace(opened),
        (reason) => wanted && setError(messageOf(reason)),
      );
    return () => {
      wanted = false;
    };
  }, []);
  if (error) {
    return (
      <main className="lab-wait">
        <h1>CHRONO / Identity Lab</h1>
        <p role="alert">La course n’a pas pu être lue. {error}</p>
        <a href="./">Revenir à CHRONO Replay</a>
      </main>
    );
  }
  if (!race) {
    return (
      <main className="lab-wait">
        <h1>CHRONO / Identity Lab</h1>
        <p role="status">Chargement de la course…</p>
      </main>
    );
  }
  return <Bench race={race} />;
}

/** Whether the user moved a moment ago: the way out must not cover the direction for long. */
function useAwake(on: boolean): boolean {
  const [awake, setAwake] = useState(true);
  useEffect(() => {
    if (!on) return undefined;
    let timer = 0;
    const wake = () => {
      setAwake(true);
      window.clearTimeout(timer);
      timer = window.setTimeout(() => setAwake(false), 3000);
    };
    wake();
    for (const type of ['pointermove', 'pointerdown', 'keydown'])
      window.addEventListener(type, wake);
    return () => {
      window.clearTimeout(timer);
      for (const type of ['pointermove', 'pointerdown', 'keydown']) {
        window.removeEventListener(type, wake);
      }
    };
  }, [on]);
  return awake;
}

/** One race, one clock, one set of choices, and one or two directions that show them. */
export function Bench({ race }: { race: Race }) {
  const [opened] = useState(() => readAddress(race, window.location.search));
  const [clock] = useState(() => {
    const created = new Clock(race.duration, race.manifest.race.sampling_s);
    created.seek(opened.time);
    return created;
  });
  const [ui, dispatch] = useReducer(reduceLab, opened.ui);
  const [error, setError] = useState('');
  const [letters, setLetters] = useState(true);
  const root = useRef<HTMLDivElement>(null);
  usePlayback(
    clock,
    race.positions,
    useCallback((reason) => setError(reason === null ? '' : messageOf(reason)), []),
  );

  const setBare = useCallback((on: boolean) => {
    dispatch({ type: 'bare', on });
    // The view fills the window in any case. The whole screen is one more step, that some browsers
    // refuse.
    if (on) root.current?.requestFullscreen?.().catch(() => undefined);
    else if (document.fullscreenElement) document.exitFullscreen().catch(() => undefined);
  }, []);
  useEffect(() => {
    const change = () => {
      if (!document.fullscreenElement) dispatch({ type: 'bare', on: false });
    };
    document.addEventListener('fullscreenchange', change);
    return () => document.removeEventListener('fullscreenchange', change);
  }, []);
  const goTo = useCallback(
    (id: ScreenId) => {
      // The end of a replayed sequence would stop the race on the other screens.
      if (id !== ui.screen) clock.endSequence();
      dispatch({ type: 'screen', id, attempt: attemptFor(race, ui.attempt, clock.time) });
    },
    [race, clock, ui.screen, ui.attempt],
  );
  useLabShortcuts({ race, clock, ui, dispatch, letters, onBare: setBare, onScreen: goTo });
  const awake = useAwake(ui.bare);

  // The address follows the choices, and the time each time the race stands still.
  useEffect(() => {
    let written = '';
    const write = () => {
      if (clock.playing) return;
      const address = addressOf(race, ui, clock.time);
      if (address === written) return;
      written = address;
      window.history.replaceState(null, '', address);
    };
    let timer = 0;
    const later = () => {
      window.clearTimeout(timer);
      timer = window.setTimeout(write, 250);
    };
    write();
    const unsubscribe = clock.subscribe(later);
    return () => {
      window.clearTimeout(timer);
      unsubscribe();
    };
  }, [race, clock, ui]);

  const toReplay = () => {
    window.location.href = `./?course=${LAB_RACE}&t=${Math.round(clock.time * 10) / 10}`;
  };
  const sides = ui.beside ? [ui.direction, ui.beside] : [ui.direction];
  const shown = directionOf(ui.direction);
  return (
    <div ref={root} className={ui.bare ? 'lab bare' : 'lab'}>
      <header className="lab-bar" hidden={ui.bare}>
        <h1>
          CHRONO <span>/ Identity Lab</span>
        </h1>
        <fieldset className="lab-choice directions">
          <legend className="hidden">Direction</legend>
          {DIRECTIONS.map((item) => (
            <button
              key={item.id}
              type="button"
              aria-pressed={item.id === ui.direction}
              onClick={() => dispatch({ type: 'direction', id: item.id })}
            >
              <span className="key" aria-hidden="true">
                {item.number}
              </span>{' '}
              {item.name}
            </button>
          ))}
        </fieldset>
        <fieldset className="lab-choice screens">
          <legend className="hidden">Écran</legend>
          {SCREENS.map((item) => (
            <button
              key={item.id}
              type="button"
              aria-pressed={item.id === ui.screen}
              onClick={() => goTo(item.id)}
            >
              <span className="key" aria-hidden="true">
                {item.letter}
              </span>{' '}
              {item.name}
            </button>
          ))}
        </fieldset>
        <div className="lab-tools">
          <label>
            <span>Comparer à</span>
            <select
              aria-label="Comparer à"
              value={ui.beside ?? ''}
              onChange={(event) =>
                dispatch({
                  type: 'beside',
                  id: event.target.value ? directionOf(event.target.value).id : null,
                })
              }
            >
              <option value="">aucune</option>
              {DIRECTIONS.filter((item) => item.id !== ui.direction).map((item) => (
                <option key={item.id} value={item.id}>
                  {item.name}
                </option>
              ))}
            </select>
          </label>
          {/* On a phone, the window is already the narrowest of these widths. */}
          <label className="widths">
            <span>Largeur</span>
            <select
              aria-label="Largeur"
              value={ui.width}
              onChange={(event) => dispatch({ type: 'width', px: Number(event.target.value) })}
            >
              {WIDTHS.map(({ px, name }) => (
                <option key={px} value={px}>
                  {px ? `${name}, ${px} px` : name}
                </option>
              ))}
            </select>
          </label>
          <button type="button" onClick={() => setBare(true)}>
            Plein écran
          </button>
          <details className="lab-help">
            <summary>Aide</summary>
            <div>
              <h2>À quoi sert cette page</h2>
              <p>
                Quatre directions visuelles pour CHRONO, sur la même course simulée, au même
                instant. Aucune n’est retenue. Les valeurs sont celles du moteur : seule leur
                présentation change.
              </p>
              <h2>Les directions</h2>
              <dl>
                {DIRECTIONS.map(({ id, name, idea }) => (
                  <div key={id}>
                    <dt>{name}</dt>
                    <dd>{idea}</dd>
                  </div>
                ))}
              </dl>
              <h2>Clavier</h2>
              <dl>
                {[...LAB_SHORTCUTS, ...SHORTCUTS.slice(0, 5)].map(([key, what]) => (
                  <div key={key}>
                    <dt>{key}</dt>
                    <dd>{what}</dd>
                  </div>
                ))}
              </dl>
              <label className="check">
                <input type="checkbox" checked={letters} onChange={() => setLetters((on) => !on)} />
                Raccourcis à une lettre ou un chiffre
              </label>
              <p>
                Polices libres, sous licence SIL OFL 1.1 :{' '}
                <a href="./identity-lab-fonts.txt">auteurs et licence</a>.
              </p>
            </div>
          </details>
          <button type="button" onClick={toReplay}>
            CHRONO Replay
          </button>
        </div>
      </header>
      {error && (
        <p className="lab-error" role="alert">
          Lecture arrêtée. {error}
        </p>
      )}
      <main className={ui.beside ? 'lab-panes two' : 'lab-panes'}>
        <h2 className="hidden">
          {shown.name}, {SCREENS.find((item) => item.id === ui.screen)?.name}
        </h2>
        {sides.map((id, rank) => {
          const direction = directionOf(id);
          const { Stage } = direction;
          return (
            <section
              key={rank === 0 ? 'first' : 'second'}
              className="lab-pane"
              aria-label={direction.name}
              style={ui.width ? ({ '--pane': `${ui.width}px` } as CSSProperties) : undefined}
            >
              <div
                key={id}
                className={`stage ${direction.className}`}
                data-direction={id}
                data-screen={ui.screen}
              >
                <Stage race={race} clock={clock} ui={ui} dispatch={dispatch} />
              </div>
            </section>
          );
        })}
      </main>
      {ui.bare && (
        <button
          type="button"
          className={awake ? 'lab-leave' : 'lab-leave asleep'}
          onClick={() => setBare(false)}
        >
          Quitter le plein écran
        </button>
      )}
    </div>
  );
}
