import type { IconSet } from '../kit/icons';

/** Triangles, discs and bars, cut in a flat: each sign could be a stencil. */
export const icons: IconSet = {
  play: 'M3 1l20 11L3 23z',
  pause: 'M2 1h8v22H2zM14 1h8v22h-8z',
  back: 'M13 1v22L0 12zM24 1v22L13 12z',
  forward: 'M11 1v22l13-11zM0 1v22l11-11z',
  replay: 'M0 1h6v22H0zM24 1v22L8 12z',
  loop: 'M12 1a11 11 0 1 1-11 11h6a5 5 0 1 0 5-5v5L3 5.500 12 0z',
  slow: 'M1 1h5v22H1zM9 6h5v12H9zM17 1l7 11-7 11z',
  previous: 'M20 0v24L2 12z',
  next: 'M4 0v24l18-12z',
  near: 'M12 0a12 12 0 1 1 0 24 12 12 0 0 1 0-24zM12 7a5 5 0 1 0 0 10 5 5 0 0 0 0-10z',
  far: 'M0 0h10L0 10zM24 24H14l10-10zM24 0v10L14 0zM0 24V14l10 10z',
  start: 'M1 1h7v22H1zM16 1h7v22h-7z',
  overtake_attempt: 'M12 1l11 13H1zM1 17h22v6H1z',
  overtake: 'M0 24L12 0l12 24-12-7z',
  overtake_failed: 'M0 0l12 24L24 0 12 7z',
  best_lap: 'M12 0l3.500 8.500L24 12l-8.500 3.500L12 24l-3.500-8.500L0 12l8.500-3.500z',
  off_track: 'M0 0h8v24H0zM12 0h12v12z',
  alert: 'M12 0l12 24H0z',
  finish: 'M0 0h8v8H0zM16 0h8v8h-8zM8 8h8v8H8zM0 16h8v8H0zM16 16h8v8h-8z',
};
