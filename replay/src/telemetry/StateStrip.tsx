import { useMemo } from 'react';
import type { Series } from '../data/positions';
import { STATE, word } from '../data/text';
import { AXIS_PX, type Line, RIGHT_PX } from './Chart';
import { runs } from './series';

/** The states, grouped by what they mean for the driver. */
const GROUPS: readonly { label: string; colour: string; states: readonly string[] }[] = [
  { label: 'Libre', colour: '#3f4855', states: ['free'] },
  { label: 'Derrière une voiture', colour: '#6f8fb5', states: ['behind'] },
  { label: 'Retenue par le trafic', colour: '#d28e05', states: ['held'] },
  { label: 'Attaque', colour: '#e24d8b', states: ['attack'] },
  { label: 'Départ ou retour sur l’axe', colour: '#c3c8d0', states: ['grid', 'launch', 'return'] },
];

interface Props {
  states: readonly string[];
  cars: readonly { line: Line; series: Series }[];
  range: readonly [number, number];
}

/** What each car was doing over time, as the engine recorded it. */
export function StateStrip({ states, cars, range: [from, to] }: Props) {
  const strips = useMemo(
    () => cars.map(({ line, series }) => ({ line, runs: runs(series.time, series.state) })),
    [cars],
  );
  const place = (time: number) => (100 * (time - from)) / (to - from);
  return (
    <figure className="chart strip">
      <figcaption>
        <strong>Situation</strong>
      </figcaption>
      {strips.map(({ line, runs: periods }) => (
        <div key={line.label} className="strip-row">
          <span className="note" style={{ width: AXIS_PX }}>
            {line.label}
          </span>
          <svg
            style={{ marginRight: RIGHT_PX }}
            role="img"
            aria-label={`Situation de la voiture ${line.label}`}
          >
            {periods
              .filter((run) => run.to > from && run.from < to)
              .map((run) => {
                const state = states[run.state];
                const group = GROUPS.find((item) => item.states.includes(state));
                const start = Math.max(0, place(run.from));
                return (
                  <rect
                    key={run.from}
                    x={`${start}%`}
                    width={`${Math.min(100, place(run.to)) - start}%`}
                    height="100%"
                    fill={group?.colour ?? '#6c7480'}
                  >
                    <title>{word(STATE, state)}</title>
                  </rect>
                );
              })}
          </svg>
        </div>
      ))}
      <ul className="legend">
        {GROUPS.map((group) => (
          <li key={group.label}>
            <span className="swatch" style={{ background: group.colour }} aria-hidden="true" />
            {group.label}
          </li>
        ))}
      </ul>
    </figure>
  );
}
