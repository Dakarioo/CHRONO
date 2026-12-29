/** The clock: playback, pause, rates, seeking, sequences; and the keys that drive it. */

import { renderHook } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { Clock, RATES } from '../playback/clock';
import { commandFor } from '../playback/shortcuts';
import { usePlayback } from '../playback/useClock';
import { load } from './fixture';

let clock: Clock;
let now: number;
/** Let the browser draw `count` images, `ms` apart. */
const frames = (count: number, ms = 16) => {
  for (let k = 0; k < count; k++) {
    now += ms;
    clock.tick(now);
  }
};
beforeEach(() => {
  clock = new Clock(100, 0.1);
  now = 5000;
  clock.tick(now);
});

describe('the clock', () => {
  it('follows real time, without drifting', () => {
    clock.play();
    frames(1000, 16.6667);
    expect(clock.time).toBeCloseTo(16.6667, 6);
  });

  it.each(RATES)('runs at %s times the speed', (rate) => {
    clock.setRate(rate);
    clock.play();
    frames(100, 20);
    expect(clock.time).toBeCloseTo(2 * rate, 9);
  });

  it('keeps its time when the rate changes, and goes on from there', () => {
    clock.play();
    frames(100, 10);
    clock.setRate(8);
    expect(clock.time).toBeCloseTo(1, 9);
    frames(100, 10);
    expect(clock.time).toBeCloseTo(9, 9);
    clock.setRate(0.25);
    frames(100, 10);
    expect(clock.time).toBeCloseTo(9.25, 9);
  });

  it('stands still while paused, however long it lasts', () => {
    clock.play();
    frames(50, 20);
    clock.pause();
    frames(500, 20);
    expect(clock.time).toBeCloseTo(1, 9);
    clock.play();
    frames(50, 20);
    expect(clock.time).toBeCloseTo(2, 9);
  });

  it('stops at the end, exactly, and starts again from the beginning', () => {
    clock.seek(99.95);
    clock.play();
    frames(10);
    expect(clock.time).toBe(100);
    expect(clock.playing).toBe(false);
    clock.toggle();
    expect(clock.time).toBe(0);
    expect(clock.playing).toBe(true);
  });

  it('goes to any time, never outside the race', () => {
    for (const [asked, given] of [
      [42.5, 42.5],
      [-3, 0],
      [1e9, 100],
      [Number.NaN, 0],
    ]) {
      clock.seek(asked);
      expect(clock.time).toBe(given);
    }
    clock.seek(50);
    clock.skip(-5);
    expect(clock.time).toBe(45);
    clock.play();
    clock.seek(10);
    frames(10, 100);
    expect(clock.time).toBeCloseTo(11, 9);
  });

  it('steps from record to record, both ways, and pauses', () => {
    clock.play();
    clock.seek(1.234);
    clock.step(1);
    expect(clock.playing).toBe(false);
    expect(clock.time).toBeCloseTo(1.3, 9);
    clock.step(-1);
    expect(clock.time).toBeCloseTo(1.2, 9);
    for (let k = 0; k < 200; k++) clock.step(1);
    expect(clock.time).toBeCloseTo(21.2, 6);
    for (let k = 0; k < 400; k++) clock.step(-1);
    expect(clock.time).toBe(0);
  });

  it('waits for the data without losing its state', () => {
    clock.play();
    frames(10, 100);
    clock.hold(true);
    frames(50, 100);
    expect(clock.time).toBeCloseTo(1, 9);
    expect(clock.playing).toBe(true);
    clock.hold(false);
    frames(10, 100);
    expect(clock.time).toBeCloseTo(2, 9);
  });

  it('plays a sequence once, or in a loop', () => {
    clock.playSequence({ from: 10, to: 12, loop: false });
    frames(300, 10);
    expect(clock.time).toBe(12);
    expect(clock.playing).toBe(false);
    // The race can go on from there.
    clock.play();
    frames(100, 10);
    expect(clock.time).toBeCloseTo(13, 9);
    clock.playSequence({ from: 10, to: 12, loop: true });
    frames(205, 10);
    expect(clock.playing).toBe(true);
    expect(clock.time).toBeGreaterThanOrEqual(10);
    expect(clock.time).toBeLessThan(10.1);
    clock.setLoop(false);
    frames(300, 10);
    expect(clock.time).toBe(12);
    clock.endSequence();
    expect(clock.sequence).toBeNull();
  });

  it('tells its listeners only what changes', () => {
    const told = vi.fn();
    const leave = clock.subscribe(told);
    frames(10);
    clock.pause();
    clock.hold(false);
    expect(told).not.toHaveBeenCalled();
    clock.play();
    clock.play();
    frames(3);
    expect(told).toHaveBeenCalledTimes(4);
    leave();
    frames(3);
    expect(told).toHaveBeenCalledTimes(4);
  });

  it('changes rate step by step, within its limits', () => {
    for (let k = 0; k < 9; k++) clock.changeRate(1);
    expect(clock.rate).toBe(8);
    for (let k = 0; k < 9; k++) clock.changeRate(-1);
    expect(clock.rate).toBe(0.25);
  });
});

describe('the playback, in a hidden tab', () => {
  afterEach(() => {
    vi.useRealTimers();
    vi.restoreAllMocks();
  });

  it('waits, instead of jumping ahead when the page is shown again', async () => {
    const race = await load();
    await race.positions.load(0);
    vi.useFakeTimers({
      toFake: ['requestAnimationFrame', 'cancelAnimationFrame', 'performance'],
    });
    const hidden = vi.spyOn(document, 'hidden', 'get').mockReturnValue(false);
    const show = (shown: boolean) => {
      hidden.mockReturnValue(!shown);
      document.dispatchEvent(new Event('visibilitychange'));
    };
    const playback = new Clock(race.duration, 0.1);
    const { unmount } = renderHook(() => usePlayback(playback, race.positions, () => undefined));
    playback.play();
    vi.advanceTimersByTime(2000);
    expect(playback.time).toBeCloseTo(2, 1);
    show(false);
    vi.advanceTimersByTime(10_000);
    show(true);
    vi.advanceTimersByTime(1000);
    expect(playback.playing).toBe(true);
    expect(playback.time).toBeCloseTo(3, 1);
    unmount();
  });
});

describe('the keys', () => {
  const press = (
    key: string,
    options: Partial<KeyboardEvent> = {},
    target?: string,
    click = false,
  ) => {
    const plain = { key, shiftKey: false, ctrlKey: false, altKey: false, metaKey: false };
    document.body.innerHTML = target ?? '';
    const element = document.body.querySelector('[data-t]') ?? document.body.firstElementChild;
    const command = commandFor({ ...plain, ...options }, element, click);
    command?.(clock);
    return command !== null;
  };

  it('drive the playback', () => {
    clock.seek(50);
    press(' ');
    expect(clock.playing).toBe(true);
    press('ArrowRight');
    expect(clock.time).toBe(55);
    press('ArrowLeft');
    press('ArrowLeft', { shiftKey: true });
    expect(clock.time).toBeCloseTo(49.9, 9);
    press('+');
    expect(clock.rate).toBe(2);
    press('-');
    expect(clock.rate).toBe(1);
    press('End');
    expect(clock.time).toBe(100);
    press('Home');
    expect(clock.time).toBe(0);
  });

  it.each([
    '<input type="text">',
    '<input type="search">',
    '<textarea></textarea>',
    '<select></select>',
    '<div contenteditable="true"></div>',
  ])('belong to the field that has the focus: %s', (field) => {
    for (const key of [' ', 'ArrowLeft', 'End', '+']) expect(press(key, {}, field)).toBe(false);
  });

  it('leave the arrows to the tabs, and the space bar to the player after a click', () => {
    const tabs = '<div role="tablist"><button data-t></button></div>';
    for (const key of ['ArrowLeft', 'ArrowRight', 'Home', 'End']) {
      expect(press(key, {}, tabs)).toBe(false);
    }
    expect(press(' ', {}, tabs)).toBe(false);
    expect(press(' ', {}, tabs, true)).toBe(true);
    expect(press('+', {}, tabs)).toBe(true);
  });

  it('leave the arrows to a table wider than its place', () => {
    const table = '<div class="scroll-x" tabindex="0"></div>';
    expect(press('ArrowRight', {}, table)).toBe(false);
    expect(press(' ', {}, table)).toBe(true);
  });

  it('leave the shortcuts of the browser alone', () => {
    expect(press('ArrowLeft', { altKey: true })).toBe(false);
    expect(press('+', { ctrlKey: true })).toBe(false);
    expect(press('a')).toBe(false);
  });

  it('let the space bar press a button reached with the keyboard, not one just clicked', () => {
    expect(press(' ', {}, '<button></button>')).toBe(false);
    expect(press(' ', {}, '<button></button>', true)).toBe(true);
    expect(press('ArrowRight', {}, '<button></button>')).toBe(true);
    expect(press('ArrowRight', {}, '<input type="range">')).toBe(true);
  });
});
