import { expect, test } from '@playwright/test'
import { login, RESEARCHER, VIEWER } from './helpers.ts'

const LIVE = 'Canlı ileri test · paper-trading' // exp-live-c3, running in the seed data

test.describe('canlı paper-trading (F4)', () => {
  test('canlı ekran akışın durumunu ve açık mumu gösterir; araştırmacı deneyi durdurur', async ({
    page,
  }) => {
    await login(page, RESEARCHER)
    await page.getByRole('main').getByRole('link', { name: LIVE, exact: true }).click()
    await expect(page).toHaveURL(/\/experiments\/exp-live-c3\/live$/)
    await expect(page.getByText('Çalışıyor', { exact: true }).first()).toBeVisible()

    // The push channel (WebSocket) is open and brings the bar that has not closed yet.
    await expect(page.getByText('Binance akışı bağlı')).toBeVisible()
    await expect(page.getByText(/Anlık güncelleme açık/)).toBeVisible()
    await expect(page.getByText(/günlük · açık mum/)).toBeVisible()
    await expect(page.getByText('Canlı takip')).toBeVisible()
    const leaderboard = page.getByRole('region', { name: 'Lider tablosu' })
    await expect(leaderboard.getByRole('link', { name: /Sıra 1:/ })).toBeVisible()

    // Prices keep arriving: the headline price changes without a reload.
    const price = page.locator('span.text-4xl')
    const before = await price.innerText()
    await expect(price).not.toHaveText(before, { timeout: 8000 })

    // Stopping asks first, then ends the experiment for good.
    await page.getByRole('button', { name: 'Canlı deneyi durdur' }).click()
    await page.getByRole('button', { name: 'Vazgeç' }).click()
    await page.getByRole('button', { name: 'Canlı deneyi durdur' }).click()
    await page.getByRole('button', { name: 'Evet, durdur' }).click()
    await expect(page.getByText('Tamamlandı')).toBeVisible()
    await expect(page.getByText('Binance akışı bağlı')).toHaveCount(0)
    await expect(page.getByRole('button', { name: 'Canlı deneyi durdur' })).toHaveCount(0)
    await expect(leaderboard.getByRole('link', { name: /Sıra 1:/ })).toBeVisible()
  })

  test('izleyici canlı deneyi izler ama durduramaz', async ({ page }) => {
    await login(page, VIEWER)
    await page.getByRole('main').getByRole('link', { name: LIVE, exact: true }).click()
    await expect(page.getByText('Binance akışı bağlı')).toBeVisible()
    await expect(page.getByText(/Anlık güncelleme açık/)).toBeVisible()
    await expect(page.getByRole('button', { name: 'Canlı deneyi durdur' })).toHaveCount(0)
  })

  test('canlı modda yeni deney kurulur ve başlatılınca çalışmaya devam eder', async ({ page }) => {
    await login(page, RESEARCHER)
    await page.getByRole('link', { name: 'Yeni deney' }).first().click()
    await page.getByLabel('Deney adı').fill('Canlı uçtan uca')
    await page.getByLabel('Mod').selectOption('live')
    await expect(page.getByLabel('Bitiş')).toBeDisabled()
    await expect(page.getByText(/kapanan günlük mumla karar verir/)).toBeVisible()
    await page.getByLabel('Başlangıç').fill('2026-11-01')
    await page.getByRole('button', { name: 'Deneyi oluştur' }).click()

    const row = page.getByRole('listitem').filter({ hasText: 'Canlı uçtan uca' })
    await expect(row.getByText('Taslak')).toBeVisible()
    await row.getByRole('button', { name: 'Başlat' }).click()
    await expect(row.getByText('Çalışıyor')).toBeVisible() // a live run has no last day
  })
})
