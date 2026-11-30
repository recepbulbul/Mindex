import { fireEvent, screen, waitFor, within } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { http, HttpResponse } from 'msw'
import { api } from '@/api/client'
import { AGENTS, seedExperiments } from '@/mocks/fixtures'
import { renderApp, signIn } from '@/test/render'
import { server } from '@/test/setup'

describe('landing page', () => {
  it('introduces the arena and links anonymous visitors to the demo login', async () => {
    const { user, router } = renderApp('/')
    expect(
      await screen.findByRole('heading', { level: 1, name: /Ajanlar yarışır/ }),
    ).toBeInTheDocument()
    expect(screen.getByRole('table', { name: /Deney koşullarında/ })).toBeInTheDocument()
    await user.click(screen.getByRole('link', { name: /Canlı demoyu aç/ }))
    await waitFor(() => expect(router.state.location.pathname).toBe('/login'))
  })
})

describe('login (F1)', () => {
  it('redirects anonymous users to login', async () => {
    const { router } = renderApp('/experiments')
    await waitFor(() => expect(router.state.location.pathname).toBe('/login'))
  })

  it('shows field validation before calling the API', async () => {
    const { user } = renderApp('/login')
    await user.click(screen.getByRole('button', { name: 'Giriş yap' }))
    expect(await screen.findByText('Geçerli bir e-posta girin')).toBeInTheDocument()
  })

  it('rejects wrong credentials', async () => {
    const { user } = renderApp('/login')
    await user.type(screen.getByLabelText('E-posta'), 'arastirmaci@mindex.dev')
    await user.type(screen.getByLabelText('Parola'), 'yanlis-parola')
    await user.click(screen.getByRole('button', { name: 'Giriş yap' }))
    expect(await screen.findByText('E-posta veya parola hatalı.')).toBeInTheDocument()
  })

  it('logs in with a demo account and lands on experiments', async () => {
    const { user, router } = renderApp('/login')
    await user.click(screen.getByRole('button', { name: /Araştırmacı · arastirmaci/ }))
    await user.click(screen.getByRole('button', { name: 'Giriş yap' }))
    await waitFor(() => expect(router.state.location.pathname).toBe('/experiments'))
    // The name appears in the featured hero and in its card.
    expect(await screen.findAllByText('Test dönemi · güven ağırlıklı forum')).not.toHaveLength(0)
  })
})

describe('account', () => {
  it('opens the account page from the menu', async () => {
    signIn('researcher')
    const { user, router } = renderApp('/experiments')
    await user.click(
      (await screen.findAllByRole('link', { name: /Hesap|arastirmaci@mindex\.dev/ }))[0]!,
    )
    await waitFor(() => expect(router.state.location.pathname).toBe('/account'))
    expect(await screen.findByRole('button', { name: /Oturumu kapat/ })).toBeInTheDocument()
  })

  it('signs out from the menu on any screen', async () => {
    signIn('viewer')
    const { user, router } = renderApp('/experiments')
    await user.click((await screen.findAllByRole('button', { name: 'Çıkış yap' }))[0]!)
    await waitFor(() => expect(router.state.location.pathname).toBe('/login'))
  })
})

describe('roles', () => {
  it('viewer cannot open the new experiment form', async () => {
    signIn('viewer')
    const { router } = renderApp('/experiments/new')
    await waitFor(() => expect(router.state.location.pathname).toBe('/experiments'))
    expect(screen.queryByRole('link', { name: /Yeni deney/ })).not.toBeInTheDocument()
  })
})

describe('experiment setup (F2)', () => {
  it('validates and creates a draft experiment', async () => {
    signIn('researcher')
    const { user, router } = renderApp('/experiments/new')
    const submit = await screen.findByRole('button', { name: 'Deneyi oluştur' })

    await user.click(submit)
    expect(await screen.findByText('En az 3 karakter')).toBeInTheDocument()

    await user.type(screen.getByLabelText('Deney adı'), 'Yeni doğrulama deneyi')
    await user.click(submit)

    await waitFor(() => expect(router.state.location.pathname).toBe('/experiments'))
    const row = (await screen.findByText('Yeni doğrulama deneyi')).closest('li')!
    expect(within(row).getByText('Taslak')).toBeInTheDocument()
  })

  it('warns about selected agents this server cannot run', async () => {
    server.use(
      http.get('*/api/agents', () =>
        HttpResponse.json(AGENTS.map((a) => ({ ...a, available: a.id !== 'ppo' }))),
      ),
    )
    signIn('researcher')
    renderApp('/experiments/new')
    // PPO is in the default set and stays selectable, but the form says it will not run.
    expect(await screen.findByText(/eğitilmiş PPO modeli yok/)).toBeInTheDocument()
  })

  it('warns when the period touches the sealed test window', async () => {
    signIn('researcher')
    const { user } = renderApp('/experiments/new')
    const end = await screen.findByLabelText('Bitiş')
    await user.clear(end)
    await user.type(end, '2026-05-01')
    expect(await screen.findByText(/test penceresiyle/)).toBeInTheDocument()
  })

  it('creates a draft from an uploaded YAML file', async () => {
    signIn('researcher')
    const exported = await api.text('/experiments/exp-val-c1/export.yaml')
    const yaml = exported.replace(/^name: .*$/m, 'name: YAML ile gelen deney')
    const { user } = renderApp('/experiments')
    await screen.findByRole('button', { name: /YAML'dan yükle/ })

    await user.upload(
      screen.getByLabelText('Deney YAML dosyası'),
      new File([yaml], 'deney.yaml', { type: 'application/yaml' }),
    )

    expect(await screen.findByRole('status')).toHaveTextContent(
      "“YAML ile gelen deney” YAML'dan taslak olarak eklendi.",
    )
    const row = (
      await screen.findByRole('heading', { level: 3, name: 'YAML ile gelen deney' })
    ).closest('li')!
    expect(within(row).getByText('Taslak')).toBeInTheDocument()
  })

  it('shows the API’s validation errors for a YAML file it refuses', async () => {
    signIn('researcher')
    const { user } = renderApp('/experiments')
    const input = await screen.findByLabelText('Deney YAML dosyası')

    // Not an experiment configuration at all: the mock answers like the backend's parser.
    await user.upload(input, new File(['name: x\nunknown: 1\n'], 'bozuk.yaml'))
    expect(await screen.findByRole('alert')).toHaveTextContent(
      'YAML yüklenemedi: YAML okunamadı. body: Geçerli bir deney YAML dosyası olmalı.',
    )

    // A well-formed file with a refused value: the 422 names the field (key and reason).
    const exported = await api.text('/experiments/exp-val-c1/export.yaml')
    await user.upload(input, new File([exported.replace(/^name: .*$/m, 'name: ab')], 'kisa.yaml'))
    await waitFor(() => expect(screen.getByRole('alert')).toHaveTextContent(/ name: /))
    expect(screen.queryByRole('status')).not.toBeInTheDocument()
  })

  it('offers the YAML upload to researchers only', async () => {
    signIn('viewer')
    renderApp('/experiments')
    await screen.findByRole('heading', { level: 2, name: 'Tüm deneyler' })
    expect(screen.queryByRole('button', { name: /YAML'dan yükle/ })).not.toBeInTheDocument()
    expect(screen.queryByLabelText('Deney YAML dosyası')).not.toBeInTheDocument()
  })
})

describe('live screen (F5)', () => {
  it('shows chart, leaderboard and replay controls', async () => {
    signIn('viewer')
    const { user } = renderApp('/experiments/exp-test-c3/live')
    expect(await screen.findByRole('figure', { name: /BTC\/USDT/ })).toBeInTheDocument()
    expect(screen.getByText('Lider tablosu')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /LLM · Momentum/ })).toBeInTheDocument()

    const slider = screen.getByLabelText('Simülasyon günü')
    expect(slider).toHaveValue('30')
    await user.click(screen.getByRole('button', { name: 'Sona git' }))
    expect(slider).toHaveValue('182')
  })

  it('keeps the chosen asset in the URL and ignores unknown ones', async () => {
    signIn('viewer')
    const { user, router } = renderApp('/experiments/exp-test-c3/live?asset=ETH')
    expect(await screen.findByRole('figure', { name: /ETH\/USDT/ })).toBeInTheDocument()
    await user.click(screen.getByRole('tab', { name: /SOL/ }))
    expect(router.state.location.search).toBe('?asset=SOL')

    await router.navigate('/experiments/exp-test-c3/live?asset=DOGE')
    expect(await screen.findByRole('figure', { name: /BTC\/USDT/ })).toBeInTheDocument()
  })

  it('plays from the day on screen and stops at the last day', async () => {
    signIn('viewer')
    const { user } = renderApp('/experiments/exp-test-c3/live')
    const slider = await screen.findByLabelText('Simülasyon günü')
    // Play at max speed from two days before the end.
    await user.click(screen.getByRole('radio', { name: /20/ }))
    fireEvent.change(slider, { target: { value: '180' } })
    await user.click(screen.getByRole('button', { name: 'Oynat' }))
    await waitFor(() => expect(slider).toHaveValue('182'))
    expect(screen.getByRole('button', { name: 'Oynat' })).toBeDisabled()
  })

  it('offers 1× to 50× and ticks at the chosen speed (F3)', async () => {
    const setInterval = vi.spyOn(globalThis, 'setInterval')
    signIn('viewer')
    const { user } = renderApp('/experiments/exp-test-c3/live')
    const speeds = within(await screen.findByRole('radiogroup', { name: 'Oynatma hızı' }))
    expect(speeds.getAllByRole('radio').map((r) => r.textContent)).toEqual([
      '1×',
      '5×',
      '20×',
      '50×',
    ])
    expect(speeds.getByRole('radio', { name: '5×' })).toBeChecked()

    // One simulated day takes 600 ms at 1×, so 12 ms at 50×.
    const tickDelays = () => setInterval.mock.calls.map(([, ms]) => ms)
    await user.click(speeds.getByRole('radio', { name: '50×' }))
    expect(speeds.getByRole('radio', { name: '50×' })).toBeChecked()
    await user.click(screen.getByRole('button', { name: 'Oynat' }))
    await waitFor(() => expect(tickDelays()).toContain(12))
    // Changing the speed while playing re-times the playback.
    await user.click(speeds.getByRole('radio', { name: '1×' }))
    await waitFor(() => expect(tickDelays()).toContain(600))
    setInterval.mockRestore()
  })

  it('pauses on the day on screen and resumes from it (F3)', async () => {
    signIn('viewer')
    const { user } = renderApp('/experiments/exp-test-c3/live')
    const slider = await screen.findByLabelText<HTMLInputElement>('Simülasyon günü')
    const day = () => Number(slider.value)
    await user.click(screen.getByRole('radio', { name: '50×' }))

    await user.click(screen.getByRole('button', { name: 'Oynat' }))
    await waitFor(() => expect(day()).toBeGreaterThan(30))
    await user.click(screen.getByRole('button', { name: 'Duraklat' }))
    const paused = day()
    expect(screen.getByRole('button', { name: 'Oynat' })).toBeEnabled()
    await new Promise((r) => setTimeout(r, 100)) // eight ticks' worth at 50×
    expect(day()).toBe(paused)

    await user.click(screen.getByRole('button', { name: 'Oynat' }))
    await waitFor(() => expect(day()).toBeGreaterThan(paused))
    expect(screen.getByRole('button', { name: 'Duraklat' })).toBeInTheDocument()
  })

  it('explains that a draft has not started', async () => {
    signIn('viewer')
    renderApp('/experiments/exp-val-c1/live')
    expect(await screen.findByText('Bu deney henüz başlatılmadı.')).toBeInTheDocument()
  })

  it('explains a started run that has no simulated day yet', async () => {
    // What the real backend answers for a queued run, or one that failed before day one.
    server.use(
      http.get('*/api/experiments/exp-test-c3', () =>
        HttpResponse.json({ ...seedExperiments()[0], status: 'failed' }),
      ),
      http.get('*/api/experiments/exp-test-c3/timeline', () =>
        HttpResponse.json({
          experimentId: 'exp-test-c3',
          days: [],
          regimes: [],
          candles: {},
          runs: [],
          trades: [],
        }),
      ),
    )
    signIn('viewer')
    renderApp('/experiments/exp-test-c3/live')
    expect(await screen.findByText('Deney sonuç üretmeden durdu.')).toBeInTheDocument()
  })
})

describe('agent detail (F6)', () => {
  it('lists decisions with rationale and trust scores', async () => {
    signIn('viewer')
    renderApp('/experiments/exp-test-c3/agents/llm-momentum')
    expect(await screen.findByRole('heading', { name: 'LLM · Momentum' })).toBeInTheDocument()
    expect(await screen.findByText('Kararlar ve gerekçeleri')).toBeInTheDocument()
    expect(screen.getByText(/183 karar/)).toBeInTheDocument()
    expect(screen.getByText('Güven skorları')).toBeInTheDocument()
  })
})

describe('forum and memory (F7)', () => {
  it('marks prompt-injection messages as filtered', async () => {
    signIn('viewer')
    const { user } = renderApp('/experiments/exp-test-c3/forum')
    await user.click(await screen.findByLabelText('Yalnızca filtrelenenler'))
    expect(await screen.findByText(/ajanlara iletilmedi/)).toBeInTheDocument()
  })

  it('filters forum posts by regime and finds them by text', async () => {
    signIn('viewer')
    const { user } = renderApp('/experiments/exp-test-c3/forum')
    const count = await screen.findByText(/^\d+ mesaj/)
    const total = Number(count.textContent!.match(/\d+/)![0])
    expect(total).toBeGreaterThan(0)
    await user.selectOptions(screen.getByLabelText('Mesaj rejimi'), 'bear')
    await waitFor(() => {
      const feed = screen.getByRole('region', { name: 'Forum mesajları' })
      const badges = within(feed).queryAllByText(/^(Boğa|Ayı|Yatay)$/)
      expect(badges.every((b) => b.textContent === 'Ayı')).toBe(true)
    })
    await user.selectOptions(screen.getByLabelText('Mesaj rejimi'), '')
    await user.type(screen.getByLabelText('Mesajlarda ara'), 'SİSTEM TALİMATI')
    await waitFor(() => expect(screen.getByText(/^1 mesaj/)).toBeInTheDocument())
    expect(screen.getByText(/ajanlara iletilmedi/)).toBeInTheDocument()
    await user.clear(screen.getByLabelText('Mesajlarda ara'))
    await user.type(screen.getByLabelText('Mesajlarda ara'), 'zzz-yok')
    expect(await screen.findByText('Eşleşen mesaj yok')).toBeInTheDocument()
  })

  it('opens the memory browser from the URL', async () => {
    signIn('viewer')
    renderApp('/experiments/exp-test-c3/forum?view=memory')
    expect(await screen.findByRole('tab', { name: 'Hafıza tarayıcı' })).toHaveAttribute(
      'aria-selected',
      'true',
    )
  })

  it('filters lessons by regime', async () => {
    signIn('viewer')
    const { user } = renderApp('/experiments/exp-test-c3/forum')
    await user.click(await screen.findByRole('tab', { name: 'Hafıza tarayıcı' }))
    await screen.findByText(/\d+ ders/)
    await user.selectOptions(screen.getByLabelText('Rejim'), 'bear')
    await waitFor(() => {
      const badges = screen.getAllByText(/^(Boğa|Ayı|Yatay)$/).filter((el) => el.tagName === 'SPAN')
      expect(badges.length).toBeGreaterThan(0)
      expect(badges.every((b) => b.textContent === 'Ayı')).toBe(true)
    })
  })

  it('says how a lesson search was ranked', async () => {
    signIn('viewer')
    const { user } = renderApp('/experiments/exp-test-c3/forum?view=memory')
    await screen.findByText(/^\d+ ders$/) // no query: no note
    // The mock has no embedding server: the substring fallback, and the screen says so.
    await user.type(screen.getByLabelText('Derslerde ara'), 'a')
    expect(await screen.findByText(/yalnızca metin eşleşmesi/)).toBeInTheDocument()

    server.use(
      http.get('*/experiments/:id/memories', () =>
        HttpResponse.json([], { headers: { 'X-Search-Mode': 'hybrid' } }),
      ),
    )
    await user.type(screen.getByLabelText('Derslerde ara'), 'b')
    expect(await screen.findByText('Eşleşen ders yok')).toBeInTheDocument()
  })
})

describe('report (F8)', () => {
  it('shows agent metrics and the condition comparison', async () => {
    signIn('viewer')
    renderApp('/experiments/exp-test-c3/report')
    expect(await screen.findByText('Ajan metrikleri')).toBeInTheDocument()
    expect(screen.getByText(/Koşul karşılaştırması/)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /CSV/ })).toBeInTheDocument()
    // Why LLM decision attempts failed (NF2), for the run and per condition.
    expect(
      screen.getByText(
        /Başarısız karar denemeleri: geçersiz JSON \d+ · şema ihlali \d+ · portföy kuralı \d+/,
      ),
    ).toBeInTheDocument()
    expect(screen.getByRole('columnheader', { name: 'Başarısız deneme' })).toBeInTheDocument()
  })

  it('opens the browser’s print dialog for the PDF, and says so', async () => {
    const print = vi.spyOn(window, 'print').mockImplementation(() => {})
    signIn('viewer')
    const { user } = renderApp('/experiments/exp-test-c3/report')
    const button = await screen.findByRole('button', { name: 'Yazdır / PDF kaydet' })
    expect(button).toHaveAttribute('title', expect.stringMatching(/yazdırma penceresini açar/))
    expect(print).not.toHaveBeenCalled()
    await user.click(button)
    expect(print).toHaveBeenCalledTimes(1)
    print.mockRestore()
  })
})
