/**
 * The only clock of the viewer. The map, the classification, the charts and the events all follow it.
 *
 * The time is never a sum of small steps: it is computed from the instant at which the playback was
 * last started, moved or changed speed. It therefore does not drift, whatever the number of images.
 */

export const RATES = [0.25, 0.5, 1, 2, 4, 8] as const;
export type Rate = (typeof RATES)[number];

/** Part of the race played on its own, once or in a loop. */
export interface Sequence {
  from: number;
  to: number;
  loop: boolean;
}

export class Clock {
  private anchorTime = 0;
  private anchorNow = 0;
  private lastNow = 0;
  private current = 0;
  private running = false;
  private speed: Rate = 1;
  private waiting = false;
  private part: Sequence | null = null;
  private readonly listeners = new Set<() => void>();

  /** `sampling` is the time between two records: the smallest step. */
  constructor(
    readonly duration: number,
    readonly sampling: number,
  ) {}

  get time(): number {
    return this.current;
  }
  get playing(): boolean {
    return this.running;
  }
  get rate(): Rate {
    return this.speed;
  }
  /** Whether the clock stands still until the positions of its time are there. */
  get held(): boolean {
    return this.waiting;
  }
  get sequence(): Sequence | null {
    return this.part;
  }

  subscribe = (listener: () => void): (() => void) => {
    this.listeners.add(listener);
    return () => this.listeners.delete(listener);
  };

  private tell(): void {
    for (const listener of this.listeners) listener();
  }

  private anchor(): void {
    this.anchorTime = this.current;
    this.anchorNow = this.lastNow;
  }

  /** Move with the time of the browser, in milliseconds. */
  tick(now: number): void {
    this.lastNow = now;
    if (!this.running || this.waiting) {
      this.anchor();
      return;
    }
    const before = this.current;
    // The time of an image is that of its beginning: it may be just before the last one known.
    const elapsed = Math.max(0, now - this.anchorNow) / 1000;
    let time = this.anchorTime + elapsed * this.speed;
    const { part } = this;
    if (part && before < part.to && time >= part.to) {
      this.current = part.loop ? part.from : part.to;
      this.running = part.loop;
      this.anchor();
      this.tell();
      return;
    }
    if (time >= this.duration) {
      time = this.duration;
      this.running = false;
    }
    if (time !== before || !this.running) {
      this.current = time;
      this.tell();
    }
  }

  play(): void {
    if (this.running) return;
    // At the end, playing again starts again.
    if (this.current >= this.duration) this.current = 0;
    this.running = true;
    this.anchor();
    this.tell();
  }

  pause(): void {
    if (!this.running) return;
    this.running = false;
    this.tell();
  }

  toggle(): void {
    if (this.running) this.pause();
    else this.play();
  }

  seek(time: number): void {
    this.current = Math.min(this.duration, Math.max(0, Number.isFinite(time) ? time : 0));
    this.anchor();
    this.tell();
  }

  /** Go some seconds forward or backward. */
  skip(seconds: number): void {
    this.seek(this.current + seconds);
  }

  /** Go to a neighbouring record, and stop there: at a record, nothing is interpolated. */
  step(direction: 1 | -1): void {
    this.running = false;
    const place = this.current / this.sampling;
    const rank = direction > 0 ? Math.floor(place + 1e-6) + 1 : Math.ceil(place - 1e-6) - 1;
    this.seek(rank * this.sampling);
  }

  setRate(rate: Rate): void {
    this.speed = rate;
    this.anchor();
    this.tell();
  }

  changeRate(direction: 1 | -1): void {
    const rank = RATES.indexOf(this.speed) + direction;
    this.setRate(RATES[Math.min(RATES.length - 1, Math.max(0, rank))]);
  }

  /** Stand still, or go on, without losing the state of the playback. */
  hold(waiting: boolean): void {
    if (waiting === this.waiting) return;
    this.waiting = waiting;
    this.anchor();
    this.tell();
  }

  playSequence(sequence: Sequence): void {
    this.part = sequence;
    this.current = Math.min(this.duration, Math.max(0, sequence.from));
    this.running = true;
    this.anchor();
    this.tell();
  }

  setLoop(loop: boolean): void {
    if (this.part) this.part = { ...this.part, loop };
    this.tell();
  }

  endSequence(): void {
    this.part = null;
    this.tell();
  }
}
