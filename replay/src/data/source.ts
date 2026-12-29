/** Where the files of a package come from: the site, a folder of the computer, or an archive. */

import { unzip } from 'fflate';
import { DataError } from './check';
import { type FileEntry, MANIFEST } from './format';

export interface Source {
  /** Bytes of a file of the package, by its path in it. */
  read(path: string): Promise<Uint8Array>;
}

const LARGEST_ARCHIVE = 500e6;

export class SiteSource implements Source {
  private readonly base: URL;

  constructor(directory: string) {
    this.base = new URL(directory.endsWith('/') ? directory : `${directory}/`, document.baseURI);
  }

  async read(path: string): Promise<Uint8Array> {
    let response: Response;
    try {
      response = await fetch(new URL(path, this.base));
    } catch {
      throw new DataError(`${path} : téléchargement impossible, vérifiez la connexion`);
    }
    if (!response.ok) throw new DataError(`${path} : introuvable (erreur ${response.status})`);
    return new Uint8Array(await response.arrayBuffer());
  }
}

class LocalSource implements Source {
  constructor(private readonly files: ReadonlyMap<string, () => Promise<Uint8Array>>) {}

  async read(path: string): Promise<Uint8Array> {
    const file = this.files.get(path);
    if (!file) throw new DataError(`${path} : ce fichier manque dans le paquet`);
    try {
      return await file();
    } catch {
      throw new DataError(`${path} : lecture impossible`);
    }
  }
}

/** Package among the files that the user gave: a whole folder, or all the files of one. */
export function folderSource(files: readonly File[]): Source {
  return local(
    new Map(
      files.map((file) => [
        file.webkitRelativePath || file.name,
        async () => new Uint8Array(await file.arrayBuffer()),
      ]),
    ),
  );
}

export async function archiveSource(file: File): Promise<Source> {
  if (file.size > LARGEST_ARCHIVE) throw new DataError(`${file.name} : archive trop grande`);
  const bytes = new Uint8Array(await file.arrayBuffer());
  const contents = await new Promise<Record<string, Uint8Array>>((resolve, reject) => {
    let total = 0;
    unzip(
      bytes,
      {
        filter: (entry) => {
          total += entry.originalSize;
          return total <= LARGEST_ARCHIVE;
        },
      },
      (error, data) =>
        error ? reject(new DataError(`${file.name} : archive illisible`)) : resolve(data),
    );
  });
  return local(new Map(Object.entries(contents).map(([path, data]) => [path, async () => data])));
}

function local(files: Map<string, () => Promise<Uint8Array>>): Source {
  const named = (name: string) =>
    [...files.keys()]
      .filter((path) => path === name || path.endsWith(`/${name}`))
      .sort((a, b) => a.length - b.length);
  const [manifest, other] = named(MANIFEST);
  if (!manifest) {
    throw new DataError(
      named('race_result.json').length
        ? 'Ce dossier est un export du moteur, pas encore un paquet de relecture. Préparez-le ' +
            'avec « uv run chrono replay prepare DOSSIER -o PAQUET », puis ouvrez le paquet.'
        : `Aucun fichier ${MANIFEST} : ce n'est pas un paquet de relecture.`,
    );
  }
  const root = manifest.slice(0, -MANIFEST.length);
  if (other && other.length === manifest.length) {
    throw new DataError('Plusieurs paquets trouvés : ouvrez le dossier d’une seule course.');
  }
  return new LocalSource(
    new Map(
      [...files]
        .filter(([path]) => path.startsWith(root))
        .map(([path, read]) => [path.slice(root.length), read]),
    ),
  );
}

/** Whether this page can compute SHA-256: browsers only allow it over HTTPS or on this computer. */
export const canHash = (): boolean => globalThis.crypto?.subtle !== undefined;

/** Read a file of the package and compare it with what the manifest says of it. */
export async function readChecked(source: Source, entry: FileEntry): Promise<Uint8Array> {
  const bytes = await source.read(entry.path);
  if (bytes.length !== entry.bytes) {
    throw new DataError(
      `${entry.path} : ${bytes.length} octets au lieu de ${entry.bytes}, fichier incomplet`,
    );
  }
  if (canHash()) {
    const hash = await crypto.subtle.digest('SHA-256', bytes as BufferSource);
    const text = Array.from(new Uint8Array(hash), (byte) => byte.toString(16).padStart(2, '0'));
    if (text.join('') !== entry.sha256) {
      throw new DataError(`${entry.path} : contenu modifié ou abîmé (SHA-256 différent)`);
    }
  }
  return bytes;
}
