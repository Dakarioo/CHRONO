/**
 * Validation of the JSON files of a package.
 *
 * A reader takes an unknown value and returns it with its type, or throws with the path of what is
 * wrong. Unknown fields are left out: a later minor version of the format may add some.
 */

/** The files are missing, altered, or do not follow the format. The message is for the user. */
export class DataError extends Error {
  override name = 'DataError';
}

export type Reader<T> = (value: unknown, path: string) => T;
export type Read<R> = R extends Reader<infer T> ? T : never;

function refuse(path: string, expected: string, value: unknown): never {
  const shown = value === undefined ? 'absent' : JSON.stringify(value)?.slice(0, 60);
  throw new DataError(`${path} : ${expected} attendu, reçu ${shown}`);
}

export const num: Reader<number> = (value, path) =>
  typeof value === 'number' && Number.isFinite(value) ? value : refuse(path, 'nombre', value);

export const count: Reader<number> = (value, path) =>
  Number.isInteger(value) && (value as number) >= 0
    ? (value as number)
    : refuse(path, 'entier positif ou nul', value);

export const str: Reader<string> = (value, path) =>
  typeof value === 'string' ? value : refuse(path, 'texte', value);

export const bool: Reader<boolean> = (value, path) =>
  typeof value === 'boolean' ? value : refuse(path, 'vrai ou faux', value);

export function constant<const T extends string>(expected: T): Reader<T> {
  return (value, path) => (value === expected ? expected : refuse(path, `« ${expected} »`, value));
}

export function nullable<T>(read: Reader<T>): Reader<T | null> {
  return (value, path) => (value === null ? null : read(value, path));
}

/** A field that the older versions of the format do not have. */
export function optional<T>(read: Reader<T>): Reader<T | null> {
  return (value, path) => (value === undefined || value === null ? null : read(value, path));
}

export function list<T>(read: Reader<T>): Reader<T[]> {
  return (value, path) =>
    Array.isArray(value)
      ? value.map((item, rank) => read(item, `${path}[${rank}]`))
      : refuse(path, 'liste', value);
}

function mapping(value: unknown, path: string): Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value)
    ? (value as Record<string, unknown>)
    : refuse(path, 'objet', value);
}

export const anything: Reader<Record<string, unknown>> = mapping;

export function dictionary<T>(read: Reader<T>): Reader<Record<string, T>> {
  return (value, path) =>
    Object.fromEntries(
      Object.entries(mapping(value, path)).map(([key, item]) => [
        key,
        read(item, `${path}.${key}`),
      ]),
    );
}

export function record<S extends Record<string, Reader<unknown>>>(
  shape: S,
): Reader<{ [K in keyof S]: Read<S[K]> }> {
  const fields = Object.entries(shape);
  return (value, path) => {
    const source = mapping(value, path);
    const result: Record<string, unknown> = {};
    for (const [key, read] of fields) result[key] = read(source[key], `${path}.${key}`);
    return result as { [K in keyof S]: Read<S[K]> };
  };
}

export function parseJson<T>(bytes: Uint8Array, name: string, read: Reader<T>): T {
  let value: unknown;
  try {
    value = JSON.parse(new TextDecoder('utf-8', { fatal: true }).decode(bytes));
  } catch {
    throw new DataError(`${name} : ce fichier n'est pas un JSON valide`);
  }
  return read(value, name);
}
