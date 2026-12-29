import { clockTime, fixed } from '../../data/text';
import type { Clock } from '../../playback/clock';
import { useClock } from '../../playback/useClock';
import type { Passage } from '../facts';
import { cell } from '../kit/controls';
import { gapOf, holds, stepFor, stripOf, ticks, useSize } from '../kit/plots';
import { between, type Duel, valueAt } from '../kit/trajectories';

interface Props {
  duel: Duel | null;
  passage: Passage;
  clock: Clock;
}

export function StripPlot({ duel, passage, clock }: Props) {
  const [ref, size] = useSize<HTMLDivElement>();
  const strip =
    duel && size.width ? stripOf(duel, size, { top: 14, right: 8, bottom: 26, left: 8 }) : null;
  const step = strip ? stepFor(strip.last - strip.first, size.width / 90) : 1;
  return (
    <div ref={ref} className="plot">
      {strip && duel && (
        <svg
          width={size.width}
          height={size.height}
          role="img"
          aria-label={`Trajectoires des voitures n° ${passage.attacker.number} et n° ${passage.target.number} sur la piste dépliée`}
        >
          <path className="road" d={strip.surface} />
          <path className="axis" d={strip.axis} />
          {ticks(strip.first, strip.last, step).map((place) => (
            <g key={place}>
              <path className="grid" d={`M${strip.x(place)} 14V${size.height - 26}`} />
              {holds(strip.x(place), size.width) && (
                <text x={strip.x(place)} y={size.height - 10}>
                  {fixed(place, 0)} m
                </text>
              )}
            </g>
          ))}
          <path className="target line" d={strip.target} />
          <path className="attacker line" d={strip.attacker} />
          <Cars duel={duel} strip={strip} passage={passage} clock={clock} />
        </svg>
      )}
      {strip && (
        <p className="note">
          Distance depuis la ligne. Largeur de la piste agrandie {fixed(strip.magnified, 0)} fois.
        </p>
      )}
    </div>
  );
}

function Cars({
  duel,
  strip,
  passage,
  clock,
}: Props & { strip: ReturnType<typeof stripOf>; duel: Duel }) {
  const time = useClock(clock, (c) => c.time);
  return (
    <>
      {(['target', 'attacker'] as const).map((role) => {
        const path = duel[role];
        const [place, aside] = [path.place, path.aside].map((v) => between(path.time, v, time));
        if (Number.isNaN(place) || time < duel.from - 0.05) return null;
        return (
          <g
            key={role}
            className={role}
            transform={`translate(${strip.x(place)} ${strip.y(aside)})`}
          >
            <rect className="chip" x="-14" y="-10" width="28" height="20" />
            <text className="chip-number" y="5">
              {passage[role].number}
            </text>
          </g>
        );
      })}
    </>
  );
}

export function GapPlot({ duel, passage, clock }: Props) {
  const [ref, size] = useSize<HTMLDivElement>();
  const gap =
    duel && size.width ? gapOf(duel, size, { top: 8, right: 8, bottom: 22, left: 34 }) : null;
  let end = -Infinity;
  return (
    <div ref={ref} className="plot">
      {gap && duel && (
        <svg width={size.width} height={size.height} role="img" aria-label="Écart au fil du temps">
          {ticks(gap.low, gap.high, stepFor(gap.high - gap.low, 4)).map((metres) => (
            <g key={metres}>
              <path
                className={metres === 0 ? 'zero' : 'grid'}
                d={`M34 ${gap.y(metres)}H${size.width - 8}`}
              />
              <text className="left" x="28" y={gap.y(metres) + 4}>
                {fixed(metres, 0)}
              </text>
            </g>
          ))}
          {[passage.started, passage.level, passage.ended].map((time) => {
            if (time === null) return null;
            const x = gap.x(time);
            const room = x - end > 48;
            end = room ? x : end;
            return (
              <g key={time}>
                <path className="event" d={`M${x} 8V${size.height - 22}`} />
                {room && holds(x, size.width) && (
                  <text x={x} y={size.height - 6}>
                    {clockTime(time)}
                  </text>
                )}
              </g>
            );
          })}
          <path className="line" d={gap.path} />
          <Now duel={duel} gap={gap} clock={clock} height={size.height} />
        </svg>
      )}
    </div>
  );
}

function Now({
  duel,
  gap,
  clock,
  height,
}: {
  duel: Duel;
  gap: ReturnType<typeof gapOf>;
  clock: Clock;
  height: number;
}) {
  const time = useClock(clock, (c) => c.time);
  const metres = valueAt(duel.gap.time, duel.gap.metres, time);
  if (time < duel.from || time > duel.to || Number.isNaN(metres)) return null;
  const x = gap.x(time);
  return (
    <>
      <path className="now" d={`M${x} 0V${height - 22}`} />
      <text
        className="reading"
        x={x + (time > (duel.from + duel.to) / 2 ? -6 : 6)}
        y="20"
        data-end={time > (duel.from + duel.to) / 2}
        {...cell('gap-now')}
      >
        {fixed(metres, 1)} m
      </text>
    </>
  );
}
