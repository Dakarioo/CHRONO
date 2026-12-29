/** What jsdom does not have: a size for the elements, canvases, media queries. */

import '@testing-library/jest-dom/vitest';
import { webcrypto } from 'node:crypto';
import { cleanup } from '@testing-library/react';
import { afterEach, vi } from 'vitest';
import { fakeContext } from './canvas';

export const SIZE = { width: 800, height: 600 };

class FakeResizeObserver {
  constructor(private readonly callback: ResizeObserverCallback) {}
  observe(target: Element): void {
    const entry = { target, contentRect: SIZE } as unknown as ResizeObserverEntry;
    this.callback([entry], this as unknown as ResizeObserver);
  }
  unobserve(): void {}
  disconnect(): void {}
}

class FakePath {
  moveTo(): void {}
  lineTo(): void {}
  closePath(): void {}
  rect(): void {}
  arc(): void {}
}

vi.stubGlobal('ResizeObserver', FakeResizeObserver);
vi.stubGlobal('Path2D', FakePath);
if (!globalThis.crypto?.subtle) vi.stubGlobal('crypto', webcrypto);
window.matchMedia ??= () =>
  ({
    matches: false,
    addEventListener: () => undefined,
    removeEventListener: () => undefined,
  }) as unknown as MediaQueryList;
HTMLCanvasElement.prototype.getContext = function getContext(this: HTMLCanvasElement) {
  return fakeContext(this);
} as unknown as HTMLCanvasElement['getContext'];
Element.prototype.scrollIntoView = () => undefined;
Element.prototype.setPointerCapture = () => undefined;

afterEach(cleanup);
