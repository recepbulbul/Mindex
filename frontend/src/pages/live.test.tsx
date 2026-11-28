import { screen, waitFor } from '@testing-library/react'
import { http, HttpResponse, ws } from 'msw'
import { describe, expect, it } from 'vitest'
import { api, ApiError } from '@/api/client'
import { liveUrl } from '@/lib/live-feed'
import type { Experiment, ExperimentCreate, LiveMessage, LiveTick, Timeline } from '@/api/types'
import { seedExperiments } from '@/mocks/fixtures'
import { setMockExperiment } from '@/mocks/handlers'
import { getSimulation } from '@/mocks/simulation'
import { formatPrice, formatUsd } from '@/lib/utils'
import { renderApp, signIn } from '@/test/render'
import { server } from '@/test/setup'

// Live paper trading (F4): the mock contract of start/stop and the push channel, and the
// live screen on top of them.
const LIVE = seedExperiments().find((e) => e.id === 'exp-live-c3')!
const LIVE_PATH = '/experiments/exp-live-c3/live'
const FEED = 'ws://*/api/ws/experiments/:id'

const CONFIG: ExperimentCreate = {
  name: 'Canlı ileri test',
  mode: 'live',
  condition: 'C0',
  startDate: '2026-11-01',
  endDate: null,
  assets: ['BTC', 'ETH'],
  agentIds: ['buy-hold-btc', 'llm-momentum'],
  seed: 2,
  commissionRate: 0.001,
  slippageBps: 5,
}

const failure = (p: Promise<unknown>) => p.catch((e: unknown) => e as ApiError)

/** Opens the push channel like the app does and collects what the server sends. */
function listen(id: string, hello: object) {
  const messages: LiveMessage[] = []
  const socket = new WebSocket(liveUrl(id))
  const closed = new Promise<number>((resolve) =>
    socket.addEventListener('close', (e) => resolve(e.code)),
  )
  socket.addEventListener('open', () => socket.send(JSON.stringify(hello)))
  socket.addEventListener('message', (e) => messages.push(JSON.parse(String(e.data))))
  return { messages, socket, closed }
}

describe('mock live contract (F4)', () => {
  it('starts a live experiment, which runs until it is stopped', async () => {
    signIn('researcher')
    const draft = await api.post<Experiment>('/experiments', CONFIG)
    expect(draft.live ?? null).toBeNull()
    const queued = await api.post<Experiment>(`/experiments/${draft.id}/start`)
    expect(queued).toMatchObject({
      status: 'queued',
      live: { stream: 'connecting', llmDown: false },
    })
    const running = await api.get<Experiment>(`/experiments/${draft.id}`)
    expect(running).toMatchObject({
      status: 'running', // not completed: live has no last day
      live: { stream: 'connected', llmDown: false },
    })
    await expect(api.delete(`/experiments/${draft.id}`)).rejects.toMatchObject({ status: 409 })

    const stopped = await api.post<Experiment>(`/experiments/${draft.id}/stop`)
    expect(stopped).toMatchObject({ status: 'completed', live: null })
    expect(await failure(api.post(`/experiments/${draft.id}/stop`))).toMatchObject({
      status: 409,
      message: '"completed" durumundaki deney durdurulamaz.',
    })
    expect(await failure(api.post(`/experiments/${draft.id}/start`))).toMatchObject({
      status: 409,
    })
  })

  it('stops only live experiments, and only for their owner', async () => {
    signIn('viewer')
    expect(await failure(api.post('/experiments/exp-live-c3/stop'))).toMatchObject({ status: 403 })
    signIn('researcher')
    expect(await failure(api.post('/experiments/exp-test-c3/stop'))).toMatchObject({
      status: 409,
      message: expect.stringMatching(/canlı/) as string,
    })
    expect(await failure(api.post('/experiments/yok/stop'))).toMatchObject({ status: 404 })
  })

  it('pushes the status and ticks after a hello with a token', async () => {
    const { messages, socket } = listen('exp-live-c3', { token: 'mock.viewer.x.y' })
    await waitFor(() => expect(messages).toHaveLength(2))
    expect(messages[0]).toEqual({ type: 'status', seq: 1, stream: 'connected', llmDown: false })
    const tick = messages[1] as LiveTick
    expect(tick).toMatchObject({ type: 'tick', seq: 2 })
    expect(Object.keys(tick.candles)).toEqual(LIVE.assets)
    // The open bar is the day after the last settled one.
    expect(tick.candles.BTC!.time > getSimulation(LIVE).days.at(-1)!).toBe(true)
    expect(tick.leaderboard.map((r) => r.agentId)).toEqual(LIVE.agentIds)
    socket.close()

    // A reconnect continues the numbering after the last message it saw.
    const again = listen('exp-live-c3', { token: 'mock.viewer.x.y', after: 41 })
    await waitFor(() => expect(again.messages.length).toBeGreaterThan(0))
    expect(again.messages[0]!.seq).toBe(42)
    again.socket.close()
  })

  it('closes the channel for strangers and unknown experiments', async () => {
    expect(await listen('exp-live-c3', {}).closed).toBe(4401)
    expect(await listen('exp-live-c3', { token: 'forged' }).closed).toBe(4401)
    expect(await listen('yok', { token: 'mock.viewer.x.y' }).closed).toBe(4404)
  })

  it('sends no ticks for an experiment that is not running live', async () => {
    const { messages, socket } = listen('exp-test-c3', { token: 'mock.viewer.x.y' })
    await new Promise((r) => setTimeout(r, 50))
    expect(messages).toEqual([])
    socket.close()
  })
})

describe('live screen in live mode (F4, F5)', () => {
  const timeline = (): Timeline => {
    const { experimentId, days, regimes, candles, runs, trades } = getSimulation(LIVE)
    return { experimentId, days, regimes, candles, runs, trades }
  }

  it('shows the stream, the open bar and live equity as they are pushed', async () => {
    signIn('viewer')
    renderApp(LIVE_PATH)
    expect(await screen.findByText('Binance akışı bağlı')).toBeInTheDocument()
    expect(await screen.findByText(/Anlık güncelleme açık/)).toBeInTheDocument()
    expect(screen.getByText(/kararlar kapanan günlük mumla verilir/)).toBeInTheDocument()
    // The pushed open bar is drawn after the last settled day.
    expect(await screen.findByText(/günlük · açık mum/)).toBeInTheDocument()
    // Viewers watch; only researchers may stop.
    expect(screen.queryByRole('button', { name: /Canlı deneyi durdur/ })).not.toBeInTheDocument()
  })

  it('values the leaderboard at the pushed prices and marks a degraded stream', async () => {
    const t = timeline()
    const leader = t.runs[2]!.agent
    const tick: LiveTick = {
      type: 'tick',
      seq: 2,
      at: '2026-11-28T12:00:00Z',
      candles: {
        BTC: { time: '2099-01-01', open: 1, high: 2, low: 1, close: 123456.78, volume: 1 },
      },
      leaderboard: [{ agentId: leader.id, equity: 987654.32 }],
    }
    server.use(
      ws.link(FEED).addEventListener('connection', ({ client }) => {
        client.addEventListener('message', (event) => {
          event.stopImmediatePropagation() // instead of the default mock feed, not besides it
          client.send(JSON.stringify({ type: 'status', seq: 1, stream: 'degraded', llmDown: true }))
          client.send(JSON.stringify(tick))
        })
      }),
    )
    signIn('viewer')
    renderApp(LIVE_PATH)
    const alerts = await screen.findAllByRole('alert')
    expect(alerts.map((a) => a.textContent)).toEqual([
      'Canlı veri yok: 5 dakikadır bağlantı kurulamıyor, yeniden deneniyor',
      'LLM sunucusuna ulaşılamıyor; son kapanan gün bekliyor, dakikada bir yeniden denenir.',
    ])
    expect(await screen.findByText(formatPrice(123456.78))).toBeInTheDocument() // the open bar
    const row = screen
      .getAllByRole('link')
      .find((a) => a.textContent.includes('Sıra') && a.textContent.includes(leader.name))!
    expect(row).toHaveTextContent('Sıra 1:')
    expect(row).toHaveTextContent(formatUsd(987654.32))
  })

  it('refetches the timeline when a day is settled and resumes after a dropped channel', async () => {
    let fetched = 0
    const hellos: { after?: number }[] = []
    let settleDayAndDrop = () => {}
    server.use(
      http.get('*/api/experiments/exp-live-c3/timeline', () => {
        fetched += 1
        return HttpResponse.json(timeline())
      }),
      ws.link(FEED).addEventListener('connection', ({ client }) => {
        client.addEventListener('message', (event) => {
          event.stopImmediatePropagation()
          hellos.push(JSON.parse(String(event.data)) as { after?: number })
          settleDayAndDrop = () => {
            client.send(JSON.stringify({ type: 'day', seq: 7, day: '2026-11-28' }))
            setTimeout(() => client.close(1011), 20) // then the server goes away
          }
        })
      }),
    )
    signIn('viewer')
    renderApp(LIVE_PATH)
    await screen.findByText('Lider tablosu')
    expect(await screen.findByText(/Anlık güncelleme açık/)).toBeInTheDocument()
    expect(hellos).toEqual([{ token: expect.any(String) as string }])
    expect(fetched).toBe(1)

    settleDayAndDrop()
    // Well before the next 2 s poll: the pushed day refetched the timeline.
    await waitFor(() => expect(fetched).toBe(2), { timeout: 1000 })
    // Without the socket the screen says so (and keeps polling) until it is back.
    expect(await screen.findByText(/Anlık bağlantı yok/)).toBeInTheDocument()
    await waitFor(() => expect(hellos).toHaveLength(2), { timeout: 4000 })
    expect(hellos[1]!.after).toBe(7) // nothing after the last message is lost
    expect(await screen.findByText(/Anlık güncelleme açık/)).toBeInTheDocument()
  }, 10_000)

  it('lets a researcher stop the experiment after confirming', async () => {
    signIn('researcher')
    const { user } = renderApp(LIVE_PATH)
    await user.click(await screen.findByRole('button', { name: /Canlı deneyi durdur/ }))
    await user.click(screen.getByRole('button', { name: 'Vazgeç' }))
    expect((await api.get<Experiment>('/experiments/exp-live-c3')).status).toBe('running')

    await user.click(screen.getByRole('button', { name: /Canlı deneyi durdur/ }))
    await user.click(screen.getByRole('button', { name: 'Evet, durdur' }))
    // Stopped: the live strip goes away and the header shows the final status.
    await waitFor(() => expect(screen.queryByText(/Binance akışı bağlı/)).not.toBeInTheDocument())
    expect((await api.get<Experiment>('/experiments/exp-live-c3')).status).toBe('completed')
    expect(screen.getByText('Lider tablosu')).toBeInTheDocument() // the results stay
  })

  it('says why a stop was refused', async () => {
    server.use(
      http.post('*/api/experiments/exp-live-c3/stop', () =>
        HttpResponse.json({ detail: 'Bu deney başka bir araştırmacıya ait.' }, { status: 403 }),
      ),
    )
    signIn('researcher')
    const { user } = renderApp(LIVE_PATH)
    await user.click(await screen.findByRole('button', { name: /Canlı deneyi durdur/ }))
    await user.click(screen.getByRole('button', { name: 'Evet, durdur' }))
    expect(await screen.findByText('Bu deney başka bir araştırmacıya ait.')).toBeInTheDocument()
  })

  it('explains the wait before the first settled day and can already be stopped', async () => {
    server.use(
      http.get('*/api/experiments/exp-live-c3/timeline', () =>
        HttpResponse.json({
          experimentId: 'exp-live-c3',
          days: [],
          regimes: [],
          candles: {},
          runs: [],
          trades: [],
        } satisfies Timeline),
      ),
    )
    signIn('researcher')
    const { user } = renderApp(LIVE_PATH)
    expect(
      await screen.findByText('Canlı deney ilk günün kapanmasını bekliyor.'),
    ).toBeInTheDocument()
    expect(screen.getByText('Binance akışı bağlı')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: /Canlı deneyi durdur/ }))
    await user.click(screen.getByRole('button', { name: 'Evet, durdur' }))
    await waitFor(() => expect(screen.queryByText(/Binance akışı bağlı/)).not.toBeInTheDocument())
    expect((await api.get<Experiment>('/experiments/exp-live-c3')).status).toBe('completed')
  })

  it('has no live strip on a replay or a stopped live experiment', async () => {
    setMockExperiment('exp-live-c3', { status: 'completed', live: null })
    signIn('researcher')
    renderApp(LIVE_PATH)
    await screen.findByText('Lider tablosu')
    expect(screen.queryByText(/Binance akışı/)).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Canlı deneyi durdur/ })).not.toBeInTheDocument()
  })
})
