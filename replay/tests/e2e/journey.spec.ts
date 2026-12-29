import { cars, expect, seek, test, timeOf } from './base';

/** What a visitor does, from the first screen to the results. */
test('the whole journey, on the short race', async ({ page }) => {
  // 1. Open the application.
  await page.goto('');
  await expect(page.getByRole('heading', { name: 'CHRONO Replay' })).toBeVisible();

  // 2. Load a race. Nothing moves before the user asks for it.
  await page.getByRole('button', { name: 'Ouvrir Course courte' }).click();
  await expect(page.getByRole('heading', { name: 'Classement' })).toBeVisible();
  const lines = page.locator('.leaderboard tbody tr');
  await expect(lines).toHaveCount(8);
  await expect(cars(page)).toHaveAttribute('data-cars', '8');
  expect(await timeOf(page)).toBe(0);

  // 3. Play.
  await page.getByRole('button', { name: 'Lecture', exact: true }).click();
  await expect.poll(() => timeOf(page)).toBeGreaterThan(1);

  // 4. Pause.
  await page.getByRole('button', { name: 'Pause' }).click();
  const stopped = await timeOf(page);
  await page.waitForTimeout(300);
  expect(await timeOf(page)).toBe(stopped);

  // 5. Select a car.
  await lines.nth(3).click();
  await expect(lines.nth(3)).toHaveClass(/selected/);
  const number = await lines.nth(3).locator('.badge').innerText();
  await expect(page.getByTestId('car-now')).toHaveAccessibleName(`Voiture n° ${number.trim()}`);
  await expect(page.locator('.plot canvas').first()).toBeVisible();

  // 6. Move in time.
  await seek(page, 200);
  await expect(page.getByTestId('time')).toHaveText('3:20,0');

  // 7. Open an event, then watch an overtake again.
  await page.getByRole('tab', { name: 'Événements' }).click();
  await page.locator('.events button', { hasText: 'Dépassement' }).first().click();
  const event = await page.locator('.events .current time').innerText();
  await expect(page.getByTestId('time')).toHaveText(event);
  await page.getByRole('tab', { name: 'Dépassements' }).click();
  await page.locator('[data-attempt] button').first().click();
  await expect(page.getByTestId('watch-phase')).toHaveText(/La tentative commence à/);
  await expect(page.getByTestId('watch-phase')).toHaveText('Tentative en cours', { timeout: 8000 });

  // 8. The classification follows.
  await page.getByRole('button', { name: 'Pause' }).click();
  await seek(page, 333);
  await expect(page.getByTestId('standing-time')).toHaveText('relevé à 5:33');
  await expect(lines.first()).toContainText('Arrivé');

  // 9. Results.
  await page.getByRole('button', { name: 'Résultats' }).click();
  const final = page.getByTestId('final').locator('tbody tr');
  await expect(final).toHaveCount(8);
  await expect(final.first()).toContainText('4:56,128');
  await expect(page.getByText('Cette course ne prédit aucune course réelle.')).toBeVisible();
  await page.getByRole('button', { name: 'Changer de course' }).click();
  await expect(page.getByRole('button', { name: 'Ouvrir Course complète' })).toBeVisible();
});
