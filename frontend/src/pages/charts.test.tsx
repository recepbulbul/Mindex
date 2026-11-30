import { screen, waitFor } from '@testing-library/react'
import { http, HttpResponse } from 'msw'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import type { AgentDetail, Timeline, Trade } from '@/api/types'
import { seedExperiments } from '@/mocks/fixtures'
import { getSimulation } from '@/mocks/simulation'
import { renderApp, signIn } from '@/test/render'
import { server } from '@/test/setup'

// What the pages hand to the chart library (F5 trade markers, F6 portfolio history). The
// other page tests replace our chart components; here they are real and Lightweight Charts
// itself is the fake, so the assertions are on its inputs, not on canvas pixels.
vi.unmock('@/components/charts/charts')

const lib = vi.hoisted(() => {
  const setMarkers = vi.fn<(markers: object[]) => void>()
  const series: { kind: string; setData: (points: object[]) => void }[] = []
  return { setMarkers, series }
})

vi.mock('lightweight-charts', () => ({
  CandlestickSeries: 'Candlestick',
  AreaSeries: 'Area',
  LineSeries: 'Line',
  ColorType: { Solid: 'solid' },
  CrosshairMode: { Magnet: 1 },
  LineStyle: { Dashed: 2 },
  LastPriceAnimationMode: { Continuous: 1 },
  createChart: () => ({
    addSeries: (kind: string) => {
      const added = { kind, setData: vi.fn<(points: object[]) => void>() }
      lib.series.push(added)
      return added
    },
    timeScale: () => ({ fitContent: () => {} }),
    remove: () => {},
  }),
  createSeriesMarkers: () => ({ setMarkers: lib.setMarkers }),
}))

beforeEach(() => {
  lib.setMarkers.mockClear()
  lib.series.length = 0
})

const EXP = seedExperiments().find((e) => e.id === 'exp-test-c3')!

describe('trade markers on the candle chart (F5)', () => {
  it('marks the chosen agent’s buys and sells on the shown asset, up to the day on screen', async () => {
    const { experimentId, days, regimes, candles, runs } = getSimulation(EXP)
    const trade = (id: string, over: Partial<Trade>): Trade => ({
      id,
      agentId: 'llm-momentum',
      day: days[10]!,
      asset: 'BTC',
      side: 'buy',
      quantity: 0.1,
      price: 100,
      fee: 0.01,
      ...over,
    })
    const timeline: Timeline = {
      experimentId,
      days,
      regimes,
      candles,
      runs,
      trades: [
        trade('t1', {}),
        trade('t2', { day: days[15]!, agentId: 'llm-contrarian', side: 'sell' }), // another agent
        trade('t3', { day: days[18]!, asset: 'ETH' }), // another asset's chart
        trade('t4', { day: days[20]!, side: 'sell' }),
        trade('t5', { day: days[40]! }), // after the day on screen (the replay opens at day 30)
      ],
    }
    server.use(
      http.get('*/api/experiments/exp-test-c3/timeline', () => HttpResponse.json(timeline)),
    )
    signIn('viewer')
    const { user } = renderApp('/experiments/exp-test-c3/live')
    await screen.findByRole('figure', { name: 'BTC/USDT günlük mum grafiği' })

    const buy = { position: 'belowBar', shape: 'arrowUp', color: '#5fdcb0' }
    const sell = { position: 'aboveBar', shape: 'arrowDown', color: '#ff7d93' }
    // The default filter is LLM · Momentum: its own trades, unlabelled.
    await waitFor(() =>
      expect(lib.setMarkers).toHaveBeenLastCalledWith([
        { time: days[10], text: '', ...buy },
        { time: days[20], text: '', ...sell },
      ]),
    )

    // Every agent: each marker says whose trade it is.
    await user.selectOptions(screen.getByLabelText('İşlemleri göster'), 'all')
    await waitFor(() =>
      expect(lib.setMarkers).toHaveBeenLastCalledWith([
        { time: days[10], text: 'momentum', ...buy },
        { time: days[15], text: 'contrarian', ...sell },
        { time: days[20], text: 'momentum', ...sell },
      ]),
    )

    // Moving on to the last day brings in the later trade.
    await user.click(screen.getByRole('button', { name: 'Sona git' }))
    await waitFor(() =>
      expect(lib.setMarkers).toHaveBeenLastCalledWith([
        { time: days[10], text: 'momentum', ...buy },
        { time: days[15], text: 'contrarian', ...sell },
        { time: days[20], text: 'momentum', ...sell },
        { time: days[40], text: 'momentum', ...buy },
      ]),
    )

    // The ETH chart shows only the ETH trade.
    await user.click(screen.getByRole('tab', { name: /^ETH/ }))
    await waitFor(() =>
      expect(lib.setMarkers).toHaveBeenLastCalledWith([
        { time: days[18], text: 'momentum', ...buy },
      ]),
    )
  })
})

describe('agent portfolio chart (F6)', () => {
  it('draws the equity of the agent-detail response', async () => {
    const run = getSimulation(EXP).runs.find((r) => r.agent.id === 'llm-momentum')!
    const detail: AgentDetail = {
      agent: run.agent,
      equity: [
        { day: '2026-04-01', equity: 10_000 },
        { day: '2026-04-02', equity: 10_250 },
        { day: '2026-04-03', equity: 9_900 },
      ],
      decisions: [],
      trustGiven: [],
      trustReceived: [],
    }
    server.use(
      http.get('*/api/experiments/exp-test-c3/agents/llm-momentum', () =>
        HttpResponse.json(detail),
      ),
    )
    signIn('viewer')
    renderApp('/experiments/exp-test-c3/agents/llm-momentum')

    expect(
      await screen.findByRole('figure', { name: 'LLM · Momentum portföy değeri' }),
    ).toBeInTheDocument()
    // One agent, one series: an area line with exactly the response's points.
    await waitFor(() => expect(lib.series).toHaveLength(1))
    expect(lib.series[0]!.kind).toBe('Area')
    expect(lib.series[0]!.setData).toHaveBeenCalledWith([
      { time: '2026-04-01', value: 10_000 },
      { time: '2026-04-02', value: 10_250 },
      { time: '2026-04-03', value: 9_900 },
    ])
    // The headline figures are computed from the same series.
    expect(screen.getByText('Portföy değeri').parentElement).toHaveTextContent(/9\.900/)
  })
})
