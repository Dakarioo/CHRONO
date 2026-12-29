import type { IconSet } from '../kit/icons';

/** Signs of a drawing: construction marks, arrows of dimensions, circles of references. */
export const icons: IconSet = {
  play: 'M6 3.500v17l14-8.500z',
  pause: 'M7 4v16M17 4v16',
  back: 'M3 12h18M3 12l5-2.500v5zM21 7v10',
  forward: 'M21 12H3M21 12l-5-2.500v5zM3 7v10',
  replay: 'M5 12a7 7 0 1 0 2.500-5.400M8 2.500L7.300 7l4.500.6',
  loop: 'M12 4a8 8 0 1 0 8 8M12 1.500L15 4l-3 2.500',
  slow: 'M4 4v16M4 12h16M10 9v6M15 9v6M20 4v16',
  previous: 'M4 12h16M4 12l6-3v6z',
  next: 'M20 12H4M20 12l-6-3v6z',
  near: 'M10 4a6 6 0 1 0 0 12 6 6 0 0 0 0-12zM14.500 14.500L21 21M10 7.500v5M7.500 10h5',
  far: 'M10 4a6 6 0 1 0 0 12 6 6 0 0 0 0-12zM14.500 14.500L21 21M7.500 10h5',
  start: 'M12 2v20M7 2h10M7 22h10',
  overtake_attempt: 'M3 12h18M21 12l-5-2.500v5zM3 5v14',
  overtake: 'M3 19C9 19 9 5 15 5h6M21 5l-4-2.300v4.600zM3 12h6',
  overtake_failed: 'M3 19c6 0 5-9 9-9s3 9 9 9M12 3v4M10 5h4',
  best_lap: 'M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM12 12V6M12 12l4 2',
  off_track: 'M3 4c5 0 6 16 18 16M9 4c4 0 5 8 12 9M17 3l4 4M21 3l-4 4',
  alert: 'M12 3l10 18H2zM12 9v6M12 17.500v1',
  finish: 'M5 2v20M5 4h14v9H5M12 4v9M5 8.500h14',
};
