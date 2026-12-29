/** The scales of this direction: they slide or fill with the recorded time, never by themselves. */

import { useMemo } from 'react';
import type { Race } from '../../data/race';
import { clockTime, fixed } from '../../data/text';
import type { Clock } from '../../playback/clock';
import { useClock } from '../../playback/useClock';
import { type Finisher, measureAt, notable, type Passage } from '../facts';
import { cell } from '../kit/controls';
import { useKnown } from '../kit/hooks';
import { Live, type LiveScene } from '../kit/Live';
import { gapOf, holds, stripOf, ticks, useSize } from '../kit/plots';
import { fontOf } from '../kit/tokens';
import { between, type Duel, valueAt } from '../kit/trajectories';

interface Shared {
  race: Race;
  clock: Clock;
}

/** Seconds shown by the ruler, and share of them that is already past. */
const RULER_S = 40;
const INDEX = 0.7;

/** Forty seconds that slide under a fixed index. An event leaves its mark when it happens. */
export function Ruler({ race, clock }: Shared) {
  const paint = useMemo(() => {
    const events = notable(race).filter(({ cars }) => cars.length > 0);
    return ({ context, width, height, tokens, time }: LiveScene) => {
      const unit = width / RULER_S;
      const now = Math.round(width * INDEX);
      const x = (at: number) => now + (at - time) * unit;
      const [from, to] = [time - now / unit, time + (width - now) / unit];
      const base = height - 20;
      context.textAlign = 'center';
      context.textBaseline = 'alphabetic';
      const fine = unit > 9 ? 0.2 : 1;
      for (const at of ticks(Math.max(0, from), Math.min(race.duration, to), fine)) {
        const second = Math.abs(at - Math.round(at)) < 0.01;
        const ten = second && Math.round(at) % 10 === 0;
        const five = second && Math.round(at) % 5 === 0;
        const length = ten ? 30 : five ? 22 : second ? 14 : 6;
        context.fillStyle = second ? tokens['--text'] : tokens['--line-strong'];
        context.globalAlpha = at > time ? 0.45 : 1;
        context.fillRect(x(at) - (ten ? 0.75 : 0.5), base - length, ten ? 1.5 : 1, length);
        if (ten) {
          context.fillStyle = tokens['--text-muted'];
          context.globalAlpha = 1;
          context.font = fontOf(tokens, 12, '--font-text', 440);
          context.fillText(clockTime(at, 0), x(at), height - 5);
        }
      }
      context.globalAlpha = 1;
      // The numbers of the cars above their instant, on two levels when two events are close.
      const ends = [-Infinity, -Infinity];
      const names: { at: number; top: number; text: string; ink: string }[] = [];
      context.font = fontOf(tokens, 13, '--font-text', 700);
      for (const event of events) {
        if (event.time_s > time + 1e-6) break;
        if (event.time_s < from) continue;
        const at = x(event.time_s);
        const level = at - ends[0] > 22 ? 0 : 1;
        const top = level ? 14 : 30;
        const main = event.type !== 'overtake_attempt';
        context.fillStyle = main ? tokens['--accent'] : tokens['--text'];
        context.fillRect(at - (main ? 1 : 0.5), top + 3, main ? 2 : 1, base - 33 - top);
        if (at - ends[level] > 22) {
          const rank = race.ranks.get(event.cars[0]) ?? 0;
          const text = String(race.starters[rank].number);
          names.push({ at, top, text, ink: main ? tokens['--accent'] : tokens['--text'] });
          ends[level] = at;
        }
      }
      // After the strokes, on the colour of the surface: no stroke may cross a number.
      for (const { at, top, text, ink } of names) {
        context.fillStyle = tokens['--surface'];
        context.fillRect(at - 9, top - 11, 18, 13);
        context.fillStyle = ink;
        context.fillText(text, at, top);
      }
      context.fillStyle = tokens['--accent'];
      context.fillRect(now - 1.5, 0, 3, height);
    };
  }, [race]);
  return (
    <Live
      clock={clock}
      paint={paint}
      className="ruler"
      label="Règle de quarante secondes : les événements à leur instant, avec le numéro de la voiture"
    />
  );
}

/** Speed on a scale that slides under the same index. The value is the last recorded one. */
export function Tape({ race, clock, car }: Shared & { car: number }) {
  const paint = useMemo(
    () =>
      ({ context, width, height, tokens, time }: LiveScene) => {
        const speed = measureAt(race, car, time)?.speed;
        const unit = width / 140;
        const now = Math.round(width / 2);
        context.textAlign = 'center';
        context.font = fontOf(tokens, 12, '--font-text', 440);
        if (speed === undefined) return;
        const x = (value: number) => now + (value - speed) * unit;
        for (const value of ticks(Math.max(0, speed - 75), speed + 75, 2)) {
          const [ten, fifty] = [value % 10 === 0, value % 50 === 0];
          const length = fifty ? 24 : ten ? 16 : 8;
          context.fillStyle = tokens['--text'];
          context.fillRect(x(value) - 0.5, 0, fifty ? 1.5 : 1, length);
          // A number cut by the edge would be read as another one.
          if (value % 20 === 0 && x(value) > 14 && x(value) < width - 14) {
            context.fillStyle = tokens['--text-muted'];
            context.fillText(String(value), x(value), height - 3);
          }
        }
        context.fillStyle = tokens['--accent'];
        context.fillRect(now - 1.5, 0, 3, height - 16);
      },
    [race, car],
  );
  return (
    <Live clock={clock} paint={paint} className="tape" label="Vitesse sur une échelle qui défile" />
  );
}

interface DuelProps {
  duel: Duel | null;
  passage: Passage;
  clock: Clock;
}

/** The gap: one stroke for each record. Nothing is drawn between two records. */
export function GapScale({ duel, passage, clock }: DuelProps) {
  const [ref, size] = useSize<HTMLDivElement>();
  const pads = { top: 58, right: 0, bottom: 26, left: 0 };
  const gap = duel && size.width ? gapOf(duel, size, pads) : null;
  const known = useKnown(passage, clock);
  const moments = [
    { name: 'Décision', time: passage.started },
    { name: 'À hauteur', time: passage.level },
    { name: known ? passage.outcome : 'Issue', time: passage.ended },
  ];
  // A name goes down one line when the one before is too close.
  let end = -Infinity;
  let line = 0;
  return (
    <div ref={ref} className="plot gap-scale">
      {gap && duel && (
        <svg width={size.width} height={size.height} role="img" aria-label="Écart à chaque relevé">
          {ticks(duel.from, duel.to, 0.5).map((time) => {
            const whole = Math.abs(time - Math.round(time)) < 0.01;
            return (
              <g key={time}>
                <path
                  className="second"
                  d={`M${gap.x(time)} ${size.height - 22}V${size.height - (whole ? 12 : 17)}`}
                />
                {whole && holds(gap.x(time), size.width, 18) && (
                  <text x={gap.x(time)} y={size.height - 1}>
                    {clockTime(time, 0)}
                  </text>
                )}
              </g>
            );
          })}
          <path className="zero" d={`M0 ${gap.y(0)}H${size.width}`} />
          <Strokes duel={duel} gap={gap} clock={clock} />
          {moments.map(({ name, time }) => {
            if (time === null) return null;
            const x = gap.x(time);
            line = x - end > 124 ? 0 : line + 1;
            end = x;
            const back = x > size.width - 124;
            return (
              <g key={name} className="moment">
                <path d={`M${x} ${4 + 18 * line}V${size.height - 22}`} />
                <text x={x + (back ? -6 : 6)} y={16 + 18 * line} data-back={back}>
                  {name} <tspan>{clockTime(time)}</tspan>
                </text>
              </g>
            );
          })}
          <Hand duel={duel} gap={gap} clock={clock} height={size.height} />
        </svg>
      )}
    </div>
  );
}

type Gap = ReturnType<typeof gapOf>;

function Strokes({ duel, gap, clock }: { duel: Duel; gap: Gap; clock: Clock }) {
  const { time, metres } = duel.gap;
  const done = useClock(clock, (c) => time.filter((at) => at <= c.time + 1e-6).length);
  const zero = gap.y(0);
  const strokes = (from: number, to: number) =>
    time
      .slice(from, to)
      .map(
        (at, k) =>
          `M${gap.x(at).toFixed(1)} ${zero.toFixed(1)}V${gap.y(metres[from + k]).toFixed(1)}`,
      )
      .join('');
  return (
    <>
      <path className="to-come" d={strokes(done, time.length)} />
      <path className="done" d={strokes(0, done)} />
    </>
  );
}

function Hand({
  duel,
  gap,
  clock,
  height,
}: {
  duel: Duel;
  gap: Gap;
  clock: Clock;
  height: number;
}) {
  const time = useClock(clock, (c) => c.time);
  if (time < duel.from || time > duel.to) return null;
  return <path className="hand" d={`M${gap.x(time)} 0V${height - 22}`} />;
}

/** The two figures that this direction puts first: how far, and for how long. */
export function DuelFigures({ duel, passage, clock }: DuelProps) {
  const gap = useClock(clock, (c) =>
    duel ? fixed(valueAt(duel.gap.time, duel.gap.metres, c.time), 1) : '–',
  );
  const since = useClock(clock, (c) => {
    const last = passage.ended ?? passage.started;
    return fixed(Math.max(0, Math.min(c.time, last) - passage.started), 1);
  });
  return (
    <dl className="figures">
      <div>
        <dt>Écart entre les deux voitures, de centre à centre</dt>
        <dd {...cell('gap-now')}>
          {gap}
          {gap !== '–' && <small> m</small>}
        </dd>
      </div>
      <div>
        <dt>
          Depuis la décision, sur{' '}
          <b {...cell('lasted')}>
            {passage.lasted === null ? '–' : `${fixed(passage.lasted, 1)}\u00a0s`}
          </b>
        </dt>
        <dd>
          {since}
          <small> s</small>
        </dd>
      </div>
    </dl>
  );
}

export function StripScale({ duel, passage, clock }: DuelProps) {
  const [ref, size] = useSize<HTMLDivElement>();
  const pads = { top: 8, right: 0, bottom: 34, left: 0 };
  const strip = duel && size.width ? stripOf(duel, size, pads) : null;
  const foot = size.height - 30;
  return (
    <div ref={ref} className="plot strip-scale">
      {strip && duel && (
        <svg
          width={size.width}
          height={size.height}
          role="img"
          aria-label={`Trajectoires des voitures n° ${passage.attacker.number} et n° ${passage.target.number} sur la piste dépliée`}
        >
          <path className="edge" d={strip.left} />
          <path className="edge" d={strip.right} />
          {ticks(strip.first, strip.last, 10).map((place) => {
            const main = Math.round(place) % 50 === 0;
            return (
              <g key={place}>
                <path className="second" d={`M${strip.x(place)} ${foot}v${main ? 12 : 6}`} />
                {main && holds(strip.x(place), size.width) && (
                  <text x={strip.x(place)} y={size.height - 4}>
                    {fixed(place, 0)} m
                  </text>
                )}
              </g>
            );
          })}
          <path className="target line" d={strip.target} />
          <path className="attacker line" d={strip.attacker} />
          <Marks duel={duel} strip={strip} passage={passage} clock={clock} />
        </svg>
      )}
    </div>
  );
}

function Marks({
  duel,
  strip,
  passage,
  clock,
}: DuelProps & { duel: Duel; strip: NonNullable<ReturnType<typeof stripOf>> }) {
  const time = useClock(clock, (c) => c.time);
  if (time < duel.from - 0.05) return null;
  return (
    <>
      {(['target', 'attacker'] as const).map((role) => {
        const { place, aside, ...path } = duel[role];
        const [x, y] = [
          strip.x(between(path.time, place, time)),
          strip.y(between(path.time, aside, time)),
        ];
        if (Number.isNaN(x)) return null;
        return (
          <g key={role} className={role} transform={`translate(${x} ${y})`}>
            <path className="stroke" d="M0-9V9" />
            <text className="number" x="7" y={role === 'target' ? -5 : 15}>
              {passage[role].number}
            </text>
          </g>
        );
      })}
    </>
  );
}

/** The arrivals on one scale of seconds. A car a lap down has no gap in seconds: it is not on it. */
export function Arrivals({ lines, selected }: { lines: readonly Finisher[]; selected: number }) {
  const [ref, size] = useSize<HTMLDivElement>();
  const seen = lines.filter((line) => line.first || line.seconds !== null);
  const last = Math.max(1, ...seen.map((line) => line.seconds ?? 0));
  const [left, right] = [14, 30];
  const x = (seconds: number) => left + (seconds / last) * (size.width - left - right);
  const ends = [-Infinity, -Infinity, -Infinity];
  return (
    <div ref={ref} className="plot arrivals">
      {size.width > 0 && (
        <svg
          width={size.width}
          height={size.height}
          role="img"
          aria-label={`Arrivées sur une échelle de ${fixed(last, 0)} secondes`}
        >
          {ticks(0, last + 1e-6, size.width / last > 6 ? 1 : 2).map((second) => {
            const [ten, five] = [second % 10 === 0, second % 5 === 0];
            return (
              <g key={second}>
                <path
                  className="second"
                  d={`M${x(second)} ${size.height - 18}v${ten ? -16 : five ? -11 : -6}`}
                />
                {ten && (
                  <text x={x(second)} y={size.height - 3}>
                    {second ? `+${second}` : '0 s'}
                  </text>
                )}
              </g>
            );
          })}
          {seen.map((line) => {
            const at = x(line.seconds ?? 0);
            const level = Math.max(
              0,
              ends.findIndex((end) => at - end > 26),
            );
            ends[level] = at;
            const top = 20 + level * 20;
            return (
              <g key={line.id} className={line.car === selected ? 'arrival on' : 'arrival'}>
                <path d={`M${at} ${top - 14}V${size.height - 18}`} />
                <text x={at + 4} y={top}>
                  {line.number}
                </text>
              </g>
            );
          })}
        </svg>
      )}
    </div>
  );
}
