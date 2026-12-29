import type { IconSet } from '../kit/icons';

/** One thin line, open ends: signs made of the strokes of a graduation. */
export const icons: IconSet = {
  play: 'M7 3v18l13-9z',
  pause: 'M8 3v18M16 3v18',
  back: 'M4 12h16M11 5l-7 7 7 7',
  forward: 'M20 12H4M13 5l7 7-7 7',
  replay: 'M4 3v18M20 12H8M14 6l-6 6 6 6',
  loop: 'M4 8h16M4 16h16M16 4l4 4M8 20l-4-4',
  slow: 'M4 3v18M8 9v6M12 9v6M16 9v6M20 3v18',
  previous: 'M15 4l-8 8 8 8',
  next: 'M9 4l8 8-8 8',
  near: 'M3 12h7M14 12h7M12 3v7M12 14v7',
  far: 'M3 3v18M21 3v18M3 12h18',
  start: 'M12 2v20',
  overtake_attempt: 'M12 14V4M8 8l4-4 4 4M5 20h14',
  overtake: 'M12 21V3M6 9l6-6 6 6',
  overtake_failed: 'M12 3v18M6 15l6 6 6-6',
  best_lap: 'M12 2v6M12 16v6M2 12h20',
  off_track: 'M4 3v18M9 12h11M15 7l5 5-5 5',
  alert: 'M12 3v11M12 19v2',
  finish: 'M8 2v20M12 2v20M16 2v20',
};
