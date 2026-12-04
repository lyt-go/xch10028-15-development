import { fetchJson, request } from './client'
import { moduleMeta } from '@/data/modules'
import type { ActionResult, EntryRow, OverviewResult, PageResult } from '@/data/types'

export { moduleMeta }

export async function listEntries(
  key: string,
  filters: Record<string, string> = {},
): Promise<PageResult> {
  const query = new URLSearchParams(filters)
  query.set('size', '200')
  const items: EntryRow[] = []
  for (let page = 1; ; page++) {
    query.set('page', String(page))
    const response = await request(`/api/${key}?${query}`)
    if (!response.ok) throw new Error('业务数据读取失败')
    const result: PageResult = await response.json()
    items.push(...result.items)
    if (!result.items.length || items.length >= result.total) {
      return { ...result, items, total: items.length }
    }
  }
}

export async function createEntry(
  key: string,
  values: Record<string, string>,
): Promise<ActionResult> {
  const response = await request(`/api/${key}`, {
    method: 'POST',
    body: JSON.stringify({ values }),
  })
  return await response.json()
}

export async function runAction(
  key: string,
  id: number,
  action: string,
): Promise<ActionResult> {
  const response = await request(`/api/${key}/${id}/actions`, {
    method: 'POST',
    body: JSON.stringify({ action }),
  })
  return await response.json()
}

export async function downloadEntries(
  key: string,
  filters: Record<string, string> = {},
): Promise<void> {
  const query = new URLSearchParams(filters).toString()
  const response = await request(`/api/${key}/export?${query}`)
  if (!response.ok) throw new Error('业务数据导出失败')
  const url = URL.createObjectURL(await response.blob())
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = `${key}.csv`
  document.body.appendChild(anchor)
  anchor.click()
  document.body.removeChild(anchor)
  URL.revokeObjectURL(url)
}

export async function loadOverview(): Promise<OverviewResult> {
  const response = await request('/api/overview')
  if (!response.ok) throw new Error('运营概览读取失败')
  return await response.json()
}

// ---- cross-module APIs ----
export function fetchTrenchGrid(siteCode = '') {
  return fetchJson<{ ok: boolean; grid: any[]; count: number }>(
    `/api/trench-grid?site_code=${encodeURIComponent(siteCode)}`,
  )
}

export function fetchStratumProfile(trenchCode = '') {
  return fetchJson<{ ok: boolean; profile: any[]; count: number }>(
    `/api/stratum-profile?trench_code=${encodeURIComponent(trenchCode)}`,
  )
}

export function fetchRestorationProgress() {
  return fetchJson<{ ok: boolean; total: number; completed: number; in_progress: number; pending: number; redo: number; completion_rate: number; env_issues: number; items: any[] }>(
    '/api/restoration-progress',
  )
}

// ---- 底片合并处置 APIs ----
async function postJson(path: string, body: unknown): Promise<any> {
  const response = await request(path, { method: 'POST', body: JSON.stringify(body) })
  return await response.json()
}

export function mergeNegatives(photoIds: number[], operator: string, masterNo = '') {
  return postJson('/api/photography-merge', { photo_ids: photoIds, operator, master_no: masterNo })
}

export function retrieveNegative(number: string) {
  return fetchJson<{ ok: boolean; message: string; master?: any; trace: any[]; 存储位置?: string }>(
    `/api/photography-retrieve?number=${encodeURIComponent(number)}`,
  )
}

export function supplementNegative(number: string, location: string, operator: string) {
  return postJson('/api/photography-supplement', { number, values: { 存储位置: location }, operator })
}

export function verifyNegative(photoId: number, operator: string) {
  return postJson('/api/photography-verify', { photo_id: photoId, operator })
}

export function replenishNegative(photoId: number, operator: string) {
  return postJson('/api/photography-replenish', { photo_id: photoId, operator })
}

export function fetchFeatureMedia(featureId: number) {
  return fetchJson<{
    ok: boolean
    feature: any
    references: any[]
    photos: any[]
    drawings: any[]
    dispositions: any[]
  }>(`/api/feature-media/${featureId}`)
}

export function archiveFeatureImage(featureId: number, number: string, operator: string) {
  return postJson(`/api/feature-media/${featureId}/archive`, { number, operator })
}
