import { useEffect, useRef } from 'react';
import uPlot from 'uplot';
import 'uplot/dist/uPlot.min.css';
import { clockTime } from '../data/text';
import type { Clock } from '../playback/clock';
import { lastAt, type Values } from './series';

/** Room of the vertical axis, shared by all the charts: their times stay aligned. */
export const AXIS_PX = 44;
export const RIGHT_PX = 8;
const HEIGHT_PX = 118;
const INK = '#a7aebb';
const GRID = '#2a2f37';

export interface Line {
  label: string;
  colour: string;
}

interface Props {
  title: string;
  unit: string;
  lines: readonly Line[];
  data: [number[], ...Values[]];
  clock: Clock;
  /** Part of the race shown, in seconds. */
  range: readonly [number, number];
  format: (value: number) => string;
  /** The value changes at once from one record to the next, instead of steadily. */
  stepped?: boolean;
  /** First place on top. */
  inverted?: boolean;
}

/** Change a text only when it is another one: the page is laid out again each time. */
function write(element: HTMLElement | null, text: string): void {
  if (element && element.textContent !== text) element.textContent = text;
}

/**
 * One measure over time. The vertical line is the time of the playback; a click moves it. The values
 * written above are those of the last record, or of the one under the pointer.
 */
export function Chart(props: Props) {
  const { title, unit, lines, data, clock, range, format, stepped, inverted } = props;
  const box = useRef<HTMLDivElement>(null);
  const values = useRef<(HTMLElement | null)[]>([]);
  const instant = useRef<HTMLSpanElement>(null);
  const plot = useRef<uPlot | null>(null);
  const window = useRef(range);
  window.current = range;
  const [from, to] = range;
  const key = lines.map((line) => line.label + line.colour).join();

  // biome-ignore lint/correctness/useExhaustiveDependencies: `key` stands for the content of `lines`, and `range` is applied by the next effect.
  useEffect(() => {
    const element = box.current;
    if (!element) return undefined;
    let hovered: number | null = null;
    const show = () => {
      const time = clock.time;
      const rank = hovered ?? lastAt(data[0], time);
      write(instant.current, hovered === null ? '' : `à ${clockTime(data[0][hovered])}`);
      lines.forEach((_, line) => {
        // The other car may have no record at this very instant: its last one is shown.
        let at = rank;
        const own = data[line + 1] as Values;
        while (at >= 0 && own[at] === null && rank - at < 2) at--;
        const value = at >= 0 ? own[at] : null;
        write(values.current[line], value === null ? '–' : format(value));
      });
      const u = plot.current;
      if (!u) return;
      const [low, high] = window.current;
      const place = `translateX(${Math.round(2 * u.valToPos(time, 'x')) / 2}px)`;
      if (cursor.style.transform !== place) cursor.style.transform = place;
      const outside = time < low || time > high;
      if (cursor.hidden !== outside) cursor.hidden = outside;
    };
    const cursor = document.createElement('div');
    cursor.className = 'playhead';
    const axis = {
      stroke: INK,
      font: '11px system-ui, "Segoe UI", sans-serif',
      grid: { stroke: GRID, width: 1 },
      ticks: { show: false },
    };
    plot.current = new uPlot(
      {
        width: Math.max(120, element.clientWidth),
        height: HEIGHT_PX,
        padding: [8, RIGHT_PX, 0, 0],
        legend: { show: false },
        cursor: {
          y: false,
          drag: { x: false, y: false },
          points: { size: 8 },
          sync: { key: 'chrono' },
        },
        scales: {
          x: { time: false, range: () => [window.current[0], window.current[1]] },
          y: inverted ? { dir: -1, range: (_, low, high) => [low - 0.5, high + 0.5] } : {},
        },
        axes: [
          { ...axis, size: 22, values: (_, ticks) => ticks.map((tick) => clockTime(tick, 0)) },
          {
            ...axis,
            size: AXIS_PX,
            incrs: inverted ? [1, 2, 5] : undefined,
            values: (_, ticks) => ticks.map((tick) => tick.toLocaleString('fr-FR')),
          },
        ],
        series: [
          {},
          ...lines.map((line) => ({
            stroke: line.colour,
            width: 2,
            points: { show: false },
            spanGaps: true,
            paths: stepped ? uPlot.paths.stepped?.({ align: 1 }) : undefined,
          })),
        ],
        hooks: {
          setCursor: [
            (u) => {
              const over = (u.cursor.left ?? -1) >= 0;
              hovered = over ? (u.cursor.idx ?? null) : null;
              show();
            },
          ],
          setScale: [() => plot.current && show()],
        },
      },
      data as uPlot.AlignedData,
      element,
    );
    const u = plot.current;
    u.over.append(cursor);
    const seek = (event: MouseEvent) => {
      const { left } = u.over.getBoundingClientRect();
      clock.seek(u.posToVal(event.clientX - left, 'x'));
    };
    u.over.addEventListener('click', seek);
    const unsubscribe = clock.subscribe(show);
    const observer = new ResizeObserver(([entry]) => {
      u.setSize({ width: Math.max(120, entry.contentRect.width), height: HEIGHT_PX });
      show();
    });
    observer.observe(element);
    show();
    return () => {
      unsubscribe();
      observer.disconnect();
      u.destroy();
      plot.current = null;
    };
  }, [data, clock, key, format, stepped, inverted]);

  useEffect(() => {
    plot.current?.setScale('x', { min: from, max: to });
  }, [from, to]);

  return (
    <figure className="chart">
      <figcaption>
        <strong>{title}</strong> <span className="note">{unit}</span>
        <span className="readout">
          {lines.map((line, rank) => (
            <span key={line.label}>
              <span className="key" style={{ background: line.colour }} aria-hidden="true" />
              <span className="note">{line.label}</span>{' '}
              <b
                ref={(element) => {
                  values.current[rank] = element;
                }}
              />
            </span>
          ))}
          <span className="note" ref={instant} />
        </span>
      </figcaption>
      <div ref={box} className="plot" />
    </figure>
  );
}
