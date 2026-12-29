import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { gunzipSync } from 'node:zlib';
import { test as base, expect, type Page } from '@playwright/test';

/** Every test fails on an error of the console, on a missing file, or on a call to another site. */
export const test = base.extend<{ watched: string[] }>({
  watched: [
    async ({ page, baseURL }, use) => {
      const faults: string[] = [];
      page.on('console', (message) => {
        if (['error', 'warning'].includes(message.type())) faults.push(message.text());
      });
      page.on('pageerror', (error) => faults.push(String(error)));
      page.on('response', (response) => {
        if (response.status() >= 400) faults.push(`${response.status()} ${response.url()}`);
      });
      page.on('request', (request) => {
        const url = request.url();
        if (/^https?:/.test(url) && !url.startsWith(baseURL ?? '')) faults.push(`outside: ${url}`);
      });
      await use(faults);
      expect(faults).toEqual([]);
    },
    { auto: true },
  ],
});
export { expect };

const FIXTURE = join(import.meta.dirname, '..', 'fixtures', 'incidents');
export const PACKAGE = join(FIXTURE, 'package');
export const EXPORT = join(FIXTURE, 'race');

export type Row = Record<string, string>;
export function rows(name: string): Row[] {
  const path = join(EXPORT, name);
  const text = name.endsWith('.gz')
    ? gunzipSync(readFileSync(path)).toString('utf-8')
    : readFileSync(path, 'utf-8');
  const [head, ...lines] = text.trimEnd().split(/\r?\n/);
  const names = head.split(',');
  return lines.map((line) =>
    Object.fromEntries(line.split(',').map((value, rank) => [names[rank], value])),
  );
}

export const cars = (page: Page) => page.getByTestId('cars');
export const timeOf = async (page: Page) => Number(await cars(page).getAttribute('data-time'));

/** Move the playback with the slider, as a user who drags it does. */
export async function seek(page: Page, time: number): Promise<void> {
  await page.getByRole('slider').evaluate((element, value) => {
    const input = element as HTMLInputElement;
    const { set } = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value') ?? {};
    set?.call(input, String(value));
    input.dispatchEvent(new Event('input', { bubbles: true }));
  }, time);
  await expect(cars(page)).toHaveAttribute('data-time', String(time));
}

export async function openRace(page: Page, id: string, time?: number): Promise<void> {
  await page.goto(`?course=${id}${time === undefined ? '' : `&t=${time}`}`);
  await expect(page.getByRole('heading', { name: 'Classement' })).toBeVisible();
  await expect(cars(page)).toHaveAttribute('data-time', String(time ?? 0));
}
