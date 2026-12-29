/**
 * From the plane of the track to the pixels of the screen.
 *
 *     px = width / 2 + (x − camera.x) · scale
 *     py = height / 2 − (y − camera.y) · scale
 *
 * `x` and `y` are in metres, `scale` in CSS pixels per metre. The Y axis is turned over: it goes up on
 * the track and down on a screen. The scale is the same on both axes, so no shape is distorted.
 */

import type { Point } from './frame';

export interface Camera {
  x: number;
  y: number;
  scale: number;
}

export interface Size {
  width: number;
  height: number;
}

export interface Bounds {
  minX: number;
  maxX: number;
  minY: number;
  maxY: number;
}

const LARGEST_SCALE = 40;

export function boundsOf(...sides: { x_m: number[]; y_m: number[] }[]): Bounds {
  const bounds = { minX: Infinity, maxX: -Infinity, minY: Infinity, maxY: -Infinity };
  for (const side of sides) {
    for (const x of side.x_m) {
      bounds.minX = Math.min(bounds.minX, x);
      bounds.maxX = Math.max(bounds.maxX, x);
    }
    for (const y of side.y_m) {
      bounds.minY = Math.min(bounds.minY, y);
      bounds.maxY = Math.max(bounds.maxY, y);
    }
  }
  return bounds;
}

/** Camera that shows a whole area, with a margin in pixels. */
export function fitAll(bounds: Bounds, size: Size, margin = 44): Camera {
  const room = (length: number) => Math.max(40, length - 2 * margin);
  return {
    x: (bounds.minX + bounds.maxX) / 2,
    y: (bounds.minY + bounds.maxY) / 2,
    scale: Math.min(
      room(size.width) / Math.max(1, bounds.maxX - bounds.minX),
      room(size.height) / Math.max(1, bounds.maxY - bounds.minY),
    ),
  };
}

export function toScreen(camera: Camera, size: Size, x: number, y: number): Point {
  return {
    x: size.width / 2 + (x - camera.x) * camera.scale,
    y: size.height / 2 - (y - camera.y) * camera.scale,
  };
}

export function toTrack(camera: Camera, size: Size, px: number, py: number): Point {
  return {
    x: camera.x + (px - size.width / 2) / camera.scale,
    y: camera.y - (py - size.height / 2) / camera.scale,
  };
}

/** Zoom that keeps the point under the pointer in its place. */
export function zoomAt(
  camera: Camera,
  size: Size,
  px: number,
  py: number,
  factor: number,
  smallest: number,
): Camera {
  const scale = Math.min(LARGEST_SCALE, Math.max(smallest, camera.scale * factor));
  const fixed = toTrack(camera, size, px, py);
  return {
    x: fixed.x - (px - size.width / 2) / scale,
    y: fixed.y + (py - size.height / 2) / scale,
    scale,
  };
}
