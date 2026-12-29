/** Canvas context that draws nothing and remembers the texts and the discs that it was given. */

export interface Drawn {
  texts: { text: string; x: number; y: number }[];
  discs: { x: number; y: number; radius: number; fill: string; stroke: string }[];
  /** Position and angle of what was drawn in a frame of its own: the bodies of the cars. */
  bodies: { x: number; y: number; angle: number }[];
}

const contexts = new WeakMap<HTMLCanvasElement, unknown>();
const drawings = new WeakMap<HTMLCanvasElement, Drawn>();

export function drawnOn(canvas: HTMLCanvasElement): Drawn {
  const drawn = drawings.get(canvas);
  if (!drawn) throw new Error('rien n’a été dessiné');
  return drawn;
}

export function fakeContext(canvas: HTMLCanvasElement): unknown {
  const known = contexts.get(canvas);
  if (known) return known;
  const drawn: Drawn = { texts: [], discs: [], bodies: [] };
  let disc = { x: 0, y: 0, radius: 0 };
  let moved = { x: 0, y: 0 };
  const state: Record<string, unknown> = {
    canvas,
    measureText: (text: string) => ({ width: 7 * text.length }),
    clearRect: () => {
      for (const list of Object.values(drawn)) list.length = 0;
    },
    fillText: (text: string, x: number, y: number) => drawn.texts.push({ text, x, y }),
    beginPath: () => {
      disc = { x: 0, y: 0, radius: 0 };
    },
    arc: (x: number, y: number, radius: number) => {
      disc = { x, y, radius };
    },
    stroke: () => {
      if (!disc.radius) return;
      const [fill, stroke] = [String(state.fillStyle), String(state.strokeStyle)];
      drawn.discs.push({ ...disc, fill, stroke });
    },
    translate: (x: number, y: number) => {
      moved = { x, y };
    },
    rotate: (angle: number) => drawn.bodies.push({ ...moved, angle }),
  };
  const context = new Proxy(state, {
    get: (target, key: string) => target[key] ?? (() => undefined),
    set: (target, key: string, value) => {
      target[key] = value;
      return true;
    },
  });
  contexts.set(canvas, context);
  drawings.set(canvas, drawn);
  return context;
}
