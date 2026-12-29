import type { Car } from '../data/format';

/** Number of a car, with the colour of its model beside it. */
export function CarBadge({ car, colour }: { car: Car; colour: string }) {
  return (
    <span className="badge">
      <span className="swatch" style={{ background: colour }} aria-hidden="true" />
      {car.number}
    </span>
  );
}
