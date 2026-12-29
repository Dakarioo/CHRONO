import type { CSSProperties } from 'react';
import { clockTime, fixed } from '../../data/text';
import type { Clock } from '../../playback/clock';
import { useClock } from '../../playback/useClock';
import type { Passage, Phase } from '../facts';
import { cell } from '../kit/controls';
import { useLessMotion, usePhase } from '../kit/hooks';
import { gapOf, stripOf, useSize } from '../kit/plots';
import { between, type Duel, valueAt } from '../kit/trajectories';

interface Props {
  duel: Duel | null;
  passage: Passage;
  clock: Clock;
}

const verbOf = (phase: Phase, { success, outcome }: Passage): string => {
  if (phase === 'before') return 'va attaquer';
  if (phase === 'during') return 'attaque';
  if (phase === 'level') return 'à hauteur';
  return success ? 'est passé' : outcome.toLowerCase();
};

/**
 * Two numbers, and the edge between them. The edge follows the recorded gap: in the middle when the
 * cars are level, to one side or the other by the share of the largest gap of the sequence.
 */
export function Split({ duel, passage, clock }: Props) {
  const less = useLessMotion();
  const phase = usePhase(passage, clock);
  const most = duel ? Math.max(1, ...duel.gap.metres.map(Math.abs)) : 1;
  const share = useClock(clock, (c) => {
    if (!duel || less) return 0;
    const at = Math.min(duel.to, Math.max(duel.from, c.time));
    const gap = between(duel.gap.time, duel.gap.metres, at);
    return Number.isNaN(gap) ? 0 : Math.round((-1000 * gap) / most) / 1000;
  });
  const gap = useClock(clock, (c) => {
    const metres = duel ? valueAt(duel.gap.time, duel.gap.metres, c.time) : Number.NaN;
    return Number.isNaN(metres) ? '–' : `${fixed(metres, 1)} m`;
  });
  const { attacker, target } = passage;
  return (
    <section
      className="split"
      aria-label="Les deux voitures"
      style={{ '--share': share } as CSSProperties}
    >
      <div className="flat attacker" key={`a${attacker.car}`}>
        <b {...cell('attacker')}>{attacker.number}</b>
        <p>
          {attacker.driver}
          <small>{attacker.vehicle}, attaque</small>
        </p>
      </div>
      <div className="flat target" key={`t${target.car}`}>
        <b {...cell('target')}>{target.number}</b>
        <p>
          {target.driver}
          <small>{target.vehicle}, est attaquée</small>
        </p>
      </div>
      <p className="verb" key={phase}>
        {verbOf(phase, passage)}
      </p>
      <p className="measure">
        <span {...cell('gap-now')}>{gap}</span>
        <small>d’écart, de centre à centre</small>
      </p>
    </section>
  );
}

export function Ribbon({ duel, passage, clock }: Props) {
  const [ref, size] = useSize<HTMLDivElement>();
  const strip =
    duel && size.width ? stripOf(duel, size, { top: 6, right: 0, bottom: 6, left: 0 }) : null;
  return (
    <div ref={ref} className="plot ribbon">
      {strip && duel && (
        <svg
          width={size.width}
          height={size.height}
          role="img"
          aria-label={`Trajectoires des voitures n° ${passage.attacker.number} et n° ${passage.target.number} sur la piste dépliée`}
        >
          <path className="road" d={strip.surface} />
          <path className="target line" d={strip.target} />
          <path className="attacker line" d={strip.attacker} />
          <Two duel={duel} strip={strip} passage={passage} clock={clock} />
        </svg>
      )}
    </div>
  );
}

function Two({
  duel,
  strip,
  passage,
  clock,
}: Props & { duel: Duel; strip: ReturnType<typeof stripOf> }) {
  const time = useClock(clock, (c) => c.time);
  if (time < duel.from - 0.05) return null;
  return (
    <>
      {(['target', 'attacker'] as const).map((role) => {
        const { place, aside, time: at } = duel[role];
        const [x, y] = [strip.x(between(at, place, time)), strip.y(between(at, aside, time))];
        if (Number.isNaN(x)) return null;
        return (
          <g key={role} className={role} transform={`translate(${x} ${y})`}>
            <circle r="17" />
            <text y="7">{passage[role].number}</text>
          </g>
        );
      })}
    </>
  );
}

/** The gap as a solid shape: above the line the target is ahead, below it the attacker is. */
export function Mass({ duel, passage, clock }: Props) {
  const [ref, size] = useSize<HTMLDivElement>();
  const gap =
    duel && size.width ? gapOf(duel, size, { top: 4, right: 0, bottom: 24, left: 0 }) : null;
  const moments = [passage.started, passage.level, passage.ended];
  let end = -Infinity;
  return (
    <div ref={ref} className="plot mass">
      {gap && duel && (
        <svg width={size.width} height={size.height} role="img" aria-label="Écart au fil du temps">
          <path className="shape" d={`${gap.path}V${gap.y(0)}H${gap.x(duel.gap.time[0])}Z`} />
          <path className="zero" d={`M0 ${gap.y(0)}H${size.width}`} />
          <text className="side" x="8" y={gap.y(0) - 10}>
            n° {passage.target.number} devant
          </text>
          <text className="side end" x={size.width - 8} y={gap.y(0) + 24}>
            n° {passage.attacker.number} devant
          </text>
          {moments.map((time) => {
            if (time === null) return null;
            const x = gap.x(time);
            const room = x - end > 56;
            end = room ? x : end;
            return (
              <g key={time}>
                <path className="moment" d={`M${x} ${size.height - 24}v7`} />
                {room && (
                  <text x={x} y={size.height - 4}>
                    {clockTime(time)}
                  </text>
                )}
              </g>
            );
          })}
          <Bar gap={gap} duel={duel} clock={clock} height={size.height} />
        </svg>
      )}
    </div>
  );
}

function Bar({
  gap,
  duel,
  clock,
  height,
}: {
  gap: ReturnType<typeof gapOf>;
  duel: Duel;
  clock: Clock;
  height: number;
}) {
  const time = useClock(clock, (c) => c.time);
  if (time < duel.from || time > duel.to) return null;
  return <path className="now" d={`M${gap.x(time)} 0V${height - 24}`} />;
}
