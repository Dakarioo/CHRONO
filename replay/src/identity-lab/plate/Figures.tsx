import { type ReactNode, useMemo } from 'react';
import type { Race } from '../../data/race';
import { clockTime, fixed } from '../../data/text';
import type { Clock } from '../../playback/clock';
import { useClock } from '../../playback/useClock';
import type { Finisher, Passage } from '../facts';
import { cell } from '../kit/controls';
import { useKnown } from '../kit/hooks';
import { lapMarks } from '../kit/marks';
import { gapOf, holds, stepFor, stripOf, ticks, useSize } from '../kit/plots';
import type { TraceScene } from '../kit/Trace';
import { between, type Duel, marksOf, valueAt } from '../kit/trajectories';

interface Props {
  race: Race;
  duel: Duel | null;
  passage: Passage;
  clock: Clock;
}

/** Arrow between two abscissas, with its value. Too short for its arrows, it takes them outside. */
function Dimension({
  from,
  to,
  y,
  className,
  children,
}: {
  from: number;
  to: number;
  y: number;
  className: string;
  children: ReactNode;
}) {
  const [a, b] = from < to ? [from, to] : [to, from];
  const inside = b - a > 26;
  const head = (x: number, way: number) => `M${x} ${y}l${-10 * way}-2.600v5.200z`;
  return (
    <g className={`dimension ${className}`}>
      <path className="stem" d={inside ? `M${a} ${y}H${b}` : `M${a - 24} ${y}H${b + 24}`} />
      <path className="head" d={head(a, inside ? -1 : 1) + head(b, inside ? 1 : -1)} />
      {children}
    </g>
  );
}

const PADS = { top: 58, right: 10, bottom: 74, left: 10 };

/** The road laid flat, dimensioned: the main drawing of the sheet of an attempt. */
export function Flat({ race, duel, passage, clock }: Props) {
  const [ref, size] = useSize<HTMLDivElement>();
  const strip = duel && size.width ? stripOf(duel, size, PADS) : null;
  const attempt = race.attempts.find((item) => item.id === passage.id);
  const marks = duel && attempt ? marksOf(duel, attempt) : null;
  const [top, foot] = [PADS.top, size.height - PADS.bottom];
  const known = useKnown(passage, clock);
  const steps = [
    { name: 'décision', place: marks?.start },
    { name: 'à hauteur', place: marks?.level },
    { name: known ? passage.outcome.toLowerCase() : 'issue', place: marks?.end },
  ];
  let end = -Infinity;
  return (
    <div ref={ref} className="plot flat">
      {strip && duel && (
        <svg
          key={duel.attempt}
          width={size.width}
          height={size.height}
          role="img"
          aria-label={`Trajectoires des voitures n° ${passage.attacker.number} et n° ${passage.target.number} sur la piste dépliée`}
        >
          <path className="road" d={strip.surface} />
          <path className="edge" d={strip.left} />
          <path className="edge" d={strip.right} />
          <path className="axis" d={strip.axis} />
          {ticks(strip.first, strip.last, 10).map((place) => {
            const main = Math.round(place) % 50 === 0;
            return (
              <g key={place}>
                <path className="tick" d={`M${strip.x(place)} ${foot}v${main ? 9 : 4}`} />
                {main && holds(strip.x(place), size.width) && (
                  <text x={strip.x(place)} y={foot + 22}>
                    {fixed(place, 0)} m
                  </text>
                )}
              </g>
            );
          })}
          <path className="target line" d={strip.target} />
          <path className="attacker line" d={strip.attacker} pathLength={1} />
          <Seconds race={race} duel={duel} strip={strip} passage={passage} />
          {steps.map(({ name, place }) => {
            if (place === null || place === undefined) return null;
            const x = strip.x(place);
            const row = x - end > 90 ? 0 : 1;
            const back = x > size.width - 90;
            end = x;
            return (
              <g key={name} className="step">
                <path d={`M${x} ${row ? 34 : 18}V${foot}`} />
                <text x={x + (back ? -4 : 4)} y={row ? 44 : 28} data-back={back}>
                  {name}
                </text>
              </g>
            );
          })}
          {marks?.start !== null && marks?.start !== undefined && (
            <Dimension
              className="start"
              from={strip.x(marks.start)}
              to={strip.x(marks.start + passage.startGap)}
              y={top - 6}
            >
              <text x={strip.x(marks.start + passage.startGap) + 14} y={top - 2} data-side="start">
                {fixed(passage.startGap, 1)} m
              </text>
            </Dimension>
          )}
          <Live race={race} duel={duel} strip={strip} passage={passage} clock={clock} foot={foot} />
        </svg>
      )}
      {strip && (
        <p className="scale-note">
          Largeur agrandie {fixed(strip.magnified, 0)} fois. Contours : une position par seconde.
        </p>
      )}
    </div>
  );
}

type Strip = ReturnType<typeof stripOf>;
const ROLES = ['target', 'attacker'] as const;

/** Outline of a car on the flat road, at its real length. */
function outline(race: Race, strip: Strip, car: number, place: number, aside: number): string {
  const { length_m, width_m } = race.starters[car].vehicle;
  const [x0, x1] = [strip.x(place - length_m / 2), strip.x(place + length_m / 2)];
  const [y0, y1] = [strip.y(aside + width_m / 2), strip.y(aside - width_m / 2)];
  return `M${x0.toFixed(1)} ${y0.toFixed(1)}H${x1.toFixed(1)}V${y1.toFixed(1)}H${x0.toFixed(1)}Z`;
}

/** The recorded place of the two cars, one second after the other. */
function Seconds({
  race,
  duel,
  strip,
  passage,
}: Omit<Props, 'clock' | 'duel'> & { duel: Duel; strip: Strip }) {
  const paths = useMemo(
    () =>
      ROLES.map((role) => {
        const { time, place, aside } = duel[role];
        return ticks(Math.ceil(duel.from), duel.to, 1)
          .map((at) => [valueAt(time, place, at), valueAt(time, aside, at)])
          .filter(([x]) => !Number.isNaN(x))
          .map(([x, y]) => outline(race, strip, passage[role].car, x, y))
          .join('');
      }),
    [race, duel, strip, passage],
  );
  return (
    <>
      {ROLES.map((role, rank) => (
        <path key={role} className={`${role} ghost`} d={paths[rank]} />
      ))}
    </>
  );
}

/** The two cars now, and the dimension that follows them. */
function Live({
  race,
  duel,
  strip,
  passage,
  clock,
  foot,
}: Omit<Props, 'duel'> & { duel: Duel; strip: Strip; foot: number }) {
  const time = useClock(clock, (c) => c.time);
  if (time < duel.from - 0.05) return null;
  const places = ROLES.map((role) => {
    const { time: at, place, aside } = duel[role];
    return [between(at, place, time), between(at, aside, time)] as const;
  });
  const gap = valueAt(duel.gap.time, duel.gap.metres, time);
  const [target, attacker] = places.map(([place]) => strip.x(place));
  const y = foot + 40;
  const middle = (target + attacker) / 2;
  return (
    <>
      {ROLES.map((role, rank) => {
        const [place, aside] = places[rank];
        if (Number.isNaN(place)) return null;
        return (
          <path
            key={role}
            className={`${role} now-car`}
            d={outline(race, strip, passage[role].car, place, aside)}
          />
        );
      })}
      {!Number.isNaN(gap) && (
        <Dimension className="live" from={attacker} to={target} y={y}>
          <path
            className="witness"
            d={`M${attacker} ${foot}V${y + 6}M${target} ${foot}V${y + 6}`}
          />
          <text
            x={Math.max(60, Math.min(strip.x(strip.last) - 60, middle))}
            y={y + 28}
            {...cell('gap-now')}
          >
            {fixed(gap, 1)} m
          </text>
        </Dimension>
      )}
    </>
  );
}

export function GapFigure({ duel, passage, clock }: Omit<Props, 'race'>) {
  const [ref, size] = useSize<HTMLDivElement>();
  const pads = { top: 12, right: 12, bottom: 38, left: 44 };
  const gap = duel && size.width ? gapOf(duel, size, pads) : null;
  const [right, foot] = [size.width - pads.right, size.height - pads.bottom];
  return (
    <div ref={ref} className="plot">
      {gap && duel && (
        <svg width={size.width} height={size.height} role="img" aria-label="Écart au fil du temps">
          {ticks(gap.low, gap.high, stepFor(gap.high - gap.low, 5)).map((metres) => (
            <g key={metres}>
              <path
                className={metres ? 'grid' : 'zero'}
                d={`M${pads.left} ${gap.y(metres)}H${right}`}
              />
              <text className="end" x={pads.left - 6} y={gap.y(metres) + 4}>
                {fixed(metres, 0)}
              </text>
            </g>
          ))}
          {ticks(duel.from, duel.to, stepFor(duel.to - duel.from, 6)).map((time) => (
            <g key={time}>
              <path className="grid" d={`M${gap.x(time)} ${pads.top}V${foot}`} />
              <text x={gap.x(time)} y={foot + 16}>
                {clockTime(time, 0)}
              </text>
            </g>
          ))}
          <rect
            className="axes"
            x={pads.left}
            y={pads.top}
            width={right - pads.left}
            height={foot - pads.top}
          />
          {[passage.started, passage.level, passage.ended].map(
            (time) =>
              time !== null && (
                <path key={time} className="moment" d={`M${gap.x(time)} ${pads.top}V${foot}`} />
              ),
          )}
          <path className="line" d={gap.path} />
          <Point duel={duel} gap={gap} clock={clock} foot={foot} />
          <text className="name" x={right} y={size.height - 3}>
            temps de course
          </text>
          <text className="name" transform={`translate(11 ${pads.top}) rotate(-90)`}>
            écart, m
          </text>
        </svg>
      )}
    </div>
  );
}

function Point({
  duel,
  gap,
  clock,
  foot,
}: {
  duel: Duel;
  gap: ReturnType<typeof gapOf>;
  clock: Clock;
  foot: number;
}) {
  const time = useClock(clock, (c) => c.time);
  const metres = between(duel.gap.time, duel.gap.metres, time);
  if (time < duel.from || time > duel.to || Number.isNaN(metres)) return null;
  const [x, y] = [gap.x(time), gap.y(metres)];
  return (
    <>
      <path className="now" d={`M${x} ${y}V${foot}`} />
      <circle className="point" cx={x} cy={y} r="4.5" />
    </>
  );
}

/** Speed of the selected car over the last minute, on millimetre paper. */
export function paperTrace({ context, width, height, tokens, series, ...scene }: TraceScene): void {
  const { first, last, top, x, now } = scene;
  const [left, foot] = [30, height - 16];
  const y = (speed: number) => foot - (speed / top) * (foot - 4);
  context.font = `11px ${tokens['--font-figure']}`;
  context.lineWidth = 0.75;
  const at = (time: number) => left + (x(time) / width) * (width - left);
  for (let mark = 0; mark <= top * 3.6 + 1; mark += 50) {
    context.strokeStyle = mark ? tokens['--chart-grid'] : tokens['--line-strong'];
    context.beginPath();
    context.moveTo(left, y(mark / 3.6));
    context.lineTo(width, y(mark / 3.6));
    context.stroke();
    context.fillStyle = tokens['--text-muted'];
    context.textAlign = 'right';
    if (mark % 100 === 0) context.fillText(String(mark), left - 4, y(mark / 3.6) + 4);
  }
  context.textAlign = 'center';
  for (let mark = Math.ceil((now - 60) / 10) * 10; mark <= now; mark += 10) {
    if (mark < 0) continue;
    context.strokeStyle = tokens['--chart-grid'];
    context.beginPath();
    context.moveTo(at(mark), 4);
    context.lineTo(at(mark), foot);
    context.stroke();
    const room = at(mark) > left + 14 && at(mark) < width - 14;
    if (room && mark % 20 === 0) context.fillText(clockTime(mark, 0), at(mark), height - 3);
  }
  context.strokeStyle = tokens['--chart-line'];
  context.lineWidth = Number(tokens['--chart-width']) || 1.25;
  context.beginPath();
  for (let k = first; k <= last; k++) {
    if (series.time[k] >= now - 60) context.lineTo(at(series.time[k]), y(series.speed[k]));
  }
  context.stroke();
  if (last < 0) return;
  context.fillStyle = tokens['--accent'];
  context.beginPath();
  context.arc(at(series.time[last]) - 3, y(series.speed[last]), 3.5, 0, 2 * Math.PI);
  context.fill();
}

/**
 * Places over the race, as the engine recorded them every second. The line of a car ends in front of
 * its row of the table: the figure and the table are read together.
 */
export function Places({
  race,
  lines,
  selected,
}: {
  race: Race;
  lines: readonly Finisher[];
  selected: number;
}) {
  const [ref, size] = useSize<HTMLDivElement>();
  const row = size.height / lines.length;
  const [left, right] = [8, 2];
  const x = (time: number) => left + (time / race.duration) * (size.width - left - right);
  const y = (place: number) => (place - 0.5) * row;
  const steps = useMemo(
    () =>
      race.starters.map((_, car) => {
        const found: [number, number][] = [];
        race.history.times.forEach((time, index) => {
          const { position } = race.history.of(car, index);
          if (found.at(-1)?.[1] !== position) found.push([time, position]);
        });
        return found;
      }),
    [race],
  );
  const path = (car: number) => {
    let last = 0;
    const parts = steps[car].map(([time, place], rank) => {
      const [at, to] = [x(time), y(place)];
      // The change is drawn over the second before the record that shows it.
      const part = rank
        ? `H${Math.max(last, x(time - 1)).toFixed(1)}L${at.toFixed(1)} ${to.toFixed(1)}`
        : `M${at.toFixed(1)} ${to.toFixed(1)}`;
      last = at;
      return part;
    });
    return `${parts.join('')}H${size.width}`;
  };
  return (
    <div ref={ref} className="plot places">
      {size.width > 0 && size.height > 0 && (
        <svg
          width={size.width}
          height={size.height}
          role="img"
          aria-label="Place de chaque voiture au fil de la course, de la grille à l’arrivée"
        >
          {lapMarks(race).map(({ lap, at }) => (
            <g key={lap}>
              <path className="grid" d={`M${x(at * race.duration)} 0V${size.height}`} />
              <text x={x(at * race.duration)} y="-6">
                {lap}
              </text>
            </g>
          ))}
          {lines
            .filter(({ car }) => car >= 0)
            .map(({ car, id, model }) => (
              <path
                key={id}
                className={`course model-${model} ${car === selected ? 'on' : ''}`}
                d={path(car)}
              />
            ))}
          <path className="course on" d={path(selected)} />
          {/* Without the table beside the figure, the lines carry the numbers themselves. */}
          {lines.map(({ id, number }, rank) => (
            <text key={id} className="last" x={size.width + 6} y={y(rank + 1) + 4}>
              {number}
            </text>
          ))}
        </svg>
      )}
    </div>
  );
}
