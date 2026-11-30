import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useRef } from 'react'
import { api } from './client'
import type {
  Agent,
  AgentDetail,
  Experiment,
  ExperimentCreate,
  ForumMessage,
  Memory,
  MemorySearchMode,
  Regime,
  Report,
  Study,
  StudyComparison,
  StudyCreate,
  Timeline,
  TrustHistoryPoint,
  TrustScore,
} from './types'

export const keys = {
  agents: ['agents'] as const,
  experiments: ['experiments'] as const,
  experiment: (id: string) => ['experiments', id] as const,
  timeline: (id: string) => ['experiments', id, 'timeline'] as const,
  agent: (id: string, agentId: string) => ['experiments', id, 'agents', agentId] as const,
  forum: (id: string) => ['experiments', id, 'forum'] as const,
  memories: (id: string, f: MemoryFilter) => ['experiments', id, 'memories', f] as const,
  report: (id: string) => ['experiments', id, 'report'] as const,
  studies: ['studies'] as const,
  study: (id: string) => ['studies', id] as const,
  comparison: (id: string) => ['studies', id, 'comparison'] as const,
}

export const useAgents = () =>
  useQuery({
    queryKey: keys.agents,
    queryFn: () => api.get<Agent[]>('/agents'),
    staleTime: Infinity,
  })

// The backend runs experiments in the background: poll while one is queued or running.
const ACTIVE: Experiment['status'][] = ['queued', 'running']
const POLL_MS = 2000

/**
 * When a run leaves queued/running, everything cached about it (experiment, timeline, agents,
 * forum, memories, report: all under `['experiments', id]`) is refetched. Without this a run
 * that finishes between two polls stays "waiting" forever: polling stops with the status and
 * the timeline's `staleTime: Infinity` keeps its last, empty answer.
 */
export function useRefreshWhenFinished(id: string, status: Experiment['status'] | undefined) {
  const qc = useQueryClient()
  const previous = useRef(status)
  useEffect(() => {
    const was = previous.current
    previous.current = status
    if (was && ACTIVE.includes(was) && status && !ACTIVE.includes(status))
      void qc.invalidateQueries({ queryKey: keys.experiment(id) })
  }, [id, status, qc])
}

export const useExperiments = () =>
  useQuery({
    queryKey: keys.experiments,
    queryFn: () => api.get<Experiment[]>('/experiments'),
    refetchInterval: (q) =>
      q.state.data?.some((e) => ACTIVE.includes(e.status)) ? POLL_MS : false,
  })

export const useExperiment = (id: string) =>
  useQuery({
    queryKey: keys.experiment(id),
    queryFn: () => api.get<Experiment>(`/experiments/${id}`),
    refetchInterval: (q) =>
      q.state.data && ACTIVE.includes(q.state.data.status) ? POLL_MS : false,
  })

/** `live`: the run is still queued or running, so new days keep arriving. */
export const useTimeline = (id: string, enabled = true, live = false) =>
  useQuery({
    queryKey: keys.timeline(id),
    queryFn: () => api.get<Timeline>(`/experiments/${id}/timeline`),
    enabled,
    staleTime: live ? 0 : Infinity,
    refetchInterval: live ? POLL_MS : false,
  })

export const useAgentDetail = (id: string, agentId: string) =>
  useQuery({
    queryKey: keys.agent(id, agentId),
    queryFn: () => api.get<AgentDetail>(`/experiments/${id}/agents/${agentId}`),
  })

export interface ForumData {
  messages: ForumMessage[]
  trust: TrustScore[]
  trustHistory: TrustHistoryPoint[]
}

export const useForum = (id: string) =>
  useQuery({
    queryKey: keys.forum(id),
    queryFn: () => api.get<ForumData>(`/experiments/${id}/forum`),
  })

export interface MemoryFilter {
  regime?: Regime | ''
  agent?: string
  q?: string
}

export const useMemories = (id: string, filter: MemoryFilter) =>
  useQuery({
    queryKey: keys.memories(id, filter),
    queryFn: () => {
      const qs = new URLSearchParams(
        Object.entries(filter).filter((e): e is [string, string] => Boolean(e[1])),
      )
      return api
        .getWithHeader<Memory[]>(`/experiments/${id}/memories?${qs}`, 'X-Search-Mode')
        .then(({ data, header }) => ({
          items: data,
          searchMode: header as MemorySearchMode | null,
        }))
    },
    placeholderData: (prev) => prev,
  })

export const useReport = (id: string) =>
  useQuery({
    queryKey: keys.report(id),
    queryFn: () => api.get<Report>(`/experiments/${id}/report`),
  })

export const useCreateExperiment = () => {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: ExperimentCreate) => api.post<Experiment>('/experiments', body),
    onSuccess: () => qc.invalidateQueries({ queryKey: keys.experiments }),
  })
}

/** Creates a draft from an exported YAML configuration (POST /experiments/import). */
export const useImportExperiment = () => {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (yaml: string) => api.postYaml<Experiment>('/experiments/import', yaml),
    onSuccess: () => qc.invalidateQueries({ queryKey: keys.experiments }),
  })
}

export const useStartExperiment = () => {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (id: string) => api.post<Experiment>(`/experiments/${id}/start`),
    onSuccess: () => qc.invalidateQueries({ queryKey: keys.experiments }),
  })
}

/** Ends a live experiment (final). The answer replaces the cached experiment at once. */
export const useStopExperiment = () => {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (id: string) => api.post<Experiment>(`/experiments/${id}/stop`),
    onSuccess: (exp) => {
      qc.setQueryData(keys.experiment(exp.id), exp)
      void qc.invalidateQueries({ queryKey: keys.experiments })
    },
  })
}

// ---------------------------------------------------------------- studies (#54)

export const useStudies = () =>
  useQuery({
    queryKey: keys.studies,
    queryFn: () => api.get<Study[]>('/studies'),
    refetchInterval: (q) =>
      q.state.data?.some((s) => ACTIVE.includes(s.status)) ? POLL_MS : false,
  })

/** Polls while a run is active; when the study settles, its comparison is refetched. */
export function useStudy(id: string) {
  const qc = useQueryClient()
  const query = useQuery({
    queryKey: keys.study(id),
    queryFn: () => api.get<Study>(`/studies/${id}`),
    refetchInterval: (q) =>
      q.state.data && ACTIVE.includes(q.state.data.status) ? POLL_MS : false,
  })
  const done = query.data?.runs.filter((r) => r.status === 'completed').length
  useEffect(() => {
    if (done !== undefined) void qc.invalidateQueries({ queryKey: keys.comparison(id) })
  }, [id, done, qc])
  return query
}

export const useStudyComparison = (id: string, enabled = true) =>
  useQuery({
    queryKey: keys.comparison(id),
    queryFn: () => api.get<StudyComparison>(`/studies/${id}/comparison`),
    enabled,
    retry: false, // 409 until a run has completed: not an error worth retrying
  })

export const useCreateStudy = () => {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: StudyCreate) => api.post<Study>('/studies', body),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: keys.studies })
      void qc.invalidateQueries({ queryKey: keys.experiments })
    },
  })
}

export const useStartStudy = () => {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (id: string) => api.post<Study>(`/studies/${id}/start`),
    onSuccess: (_, id) => {
      void qc.invalidateQueries({ queryKey: keys.study(id) })
      void qc.invalidateQueries({ queryKey: keys.studies })
      void qc.invalidateQueries({ queryKey: keys.experiments })
    },
  })
}
