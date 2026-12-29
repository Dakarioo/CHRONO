import { expect, test } from './base';

/** The four directions in every browser engine: one visit, without leaving the page. */
test('the twelve compositions, one after the other', async ({ page }) => {
  await page.goto('identity-lab.html?t=101.2');
  const stage = page.locator('.stage');
  for (const direction of ['1', '2', '3', '4']) {
    await page.keyboard.press(`Digit${direction}`);
    for (const letter of ['a', 'b', 'c']) {
      await page.keyboard.press(letter);
      await expect(stage).toHaveAttribute(
        'data-screen',
        { a: 'course', b: 'depassement', c: 'resultats' }[letter] ?? '',
      );
      await expect(stage.locator('[data-cell=clock]')).toHaveText('1:41,2');
      await expect(stage.locator('tr[data-car]')).toHaveCount(letter === 'b' ? 0 : 20);
      if (letter !== 'c') {
        const cars = stage.getByTestId('lab-cars');
        await expect(cars).toHaveAttribute('data-cars', '20');
        await expect(cars).toHaveAttribute('data-time', '101.2');
      }
      const wide = await page
        .locator('.lab-pane')
        .evaluate((pane) => pane.scrollWidth - pane.clientWidth);
      expect(wide, `direction ${direction}, écran ${letter}`).toBe(0);
    }
  }
  await page.keyboard.press('a');
  await page.keyboard.press('Space');
  await expect
    .poll(async () => Number(await stage.getByTestId('lab-cars').getAttribute('data-time')))
    .toBeGreaterThan(102);
});
