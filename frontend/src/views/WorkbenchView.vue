<template>
  <section class="page" :data-module="meta.key">
    <header class="page-head">
      <div>
        <h2>{{ meta.name }}</h2>
        <p class="page-desc">{{ meta.desc }}</p>
      </div>
      <div class="page-actions">
        <button class="btn primary" data-testid="open-create" type="button" @click="openCreate">登记{{ meta.entity }}</button>
        <button class="btn" data-testid="export" type="button" @click="exportRows">导出{{ meta.name }}清单</button>
      </div>
    </header>

    <div class="stat-row">
      <article v-for="item in stats" :key="item.label" class="stat-card">
        <span class="stat-label">{{ item.label }}</span>
        <strong class="stat-value">{{ item.value }}</strong>
      </article>
    </div>

    <!-- 探方布局图 (trench_layout) -->
    <section v-if="meta.key === 'trench_layout' && trenchGrid" class="viz-section">
      <h3>探方布局平面图</h3>
      <div class="trench-grid">
        <div v-for="cell in trenchGrid" :key="cell.id" class="trench-cell" :class="'status-' + cell.status" :title="`${cell.code}: ${cell.coord} (${cell.size}) - ${cell.strata_count}层`">
          <span class="cell-code">{{ cell.code }}</span>
          <span class="cell-strata">{{ cell.strata_count }}层</span>
        </div>
        <div v-if="!trenchGrid.length" class="empty-state">暂无探方布设数据</div>
      </div>
    </section>

    <!-- 地层柱状图 (stratum_record) -->
    <section v-if="meta.key === 'stratum_record' && stratumProfile.length" class="viz-section">
      <h3>地层柱状图</h3>
      <div class="stratum-column">
        <div v-for="(layer, idx) in stratumProfile" :key="layer.id" class="stratum-layer" :style="{ height: layer.thickness ? layer.thickness.replace(/[^0-9.]/g,'') * 3 + 'px' : '60px', order: idx }" :title="`${layer.code}: ${layer.description}`">
          <div class="layer-header">
            <strong>{{ layer.code }}</strong>
            <span class="layer-thickness">{{ layer.thickness }}</span>
          </div>
          <div class="layer-detail">
            <span class="layer-soil">{{ layer.soil_color }}</span>
            <span class="layer-items">遗物{{ layer.artifact_count }} | 土样{{ layer.sample_count }}</span>
          </div>
          <div class="layer-status" :class="layer.status">{{ layer.status }}</div>
        </div>
      </div>
    </section>

    <!-- 文物修复进度 (restoration_record) -->
    <section v-if="meta.key === 'restoration_record' && restorationData" class="viz-section">
      <h3>文物修复进度看板</h3>
      <div class="restoration-dashboard">
        <div class="resto-stats">
          <div class="resto-stat"><span>待修复</span><strong>{{ restorationData.pending }}</strong></div>
          <div class="resto-stat"><span>修复中</span><strong class="in-progress">{{ restorationData.in_progress }}</strong></div>
          <div class="resto-stat"><span>已完成</span><strong class="completed">{{ restorationData.completed }}</strong></div>
          <div class="resto-stat"><span>需重做</span><strong class="redo">{{ restorationData.redo }}</strong></div>
          <div class="resto-stat"><span>环境异常</span><strong class="alert">{{ restorationData.env_issues }}</strong></div>
        </div>
        <div class="progress-bar-wrap">
          <div class="progress-bar">
            <div class="progress-fill" :style="{ width: restorationData.completion_rate + '%' }"></div>
          </div>
          <span class="progress-label">完成率 {{ restorationData.completion_rate }}%</span>
        </div>
        <div class="resto-list" v-if="restorationData.items">
          <div v-for="item in restorationData.items" :key="item.id" class="resto-item" :class="'s-' + item.status">
            <span class="ri-object">{{ item.object }}</span>
            <span class="ri-type" v-if="item.artifact_type">{{ item.artifact_type }}</span>
            <span class="ri-method">{{ item.method }}</span>
            <span class="ri-status">{{ item.status }}</span>
          </div>
        </div>
      </div>
    </section>

    <!-- 底片合并处置台 (photography_log) -->
    <section v-if="meta.key === 'photography_log'" class="viz-section">
      <h3>底片合并处置台</h3>
      <p class="panel-hint">同一实际底片（同遗迹、同比例尺、同拍摄角度）的副本可勾选后批量合并；不同遗迹、比例尺或拍摄角度的图片不得归为同一底片，即使文件名相同。</p>
      <div class="table-scroll"><table class="data-table merge-table">
        <thead>
          <tr><th>选</th><th>底片编号</th><th>拍摄对象</th><th>拍摄角度</th><th>比例尺</th><th>字节核验</th><th>合并角色</th><th>主件编号</th><th>操作</th></tr>
        </thead>
        <tbody>
          <tr v-for="photo in rows" :key="String(photo.id)">
            <td><input type="checkbox" :value="Number(photo.id)" v-model="mergeSelection" :data-testid="`merge-check-${photo.id}`" /></td>
            <td>{{ photo['底片编号'] ?? '—' }}</td>
            <td>{{ photo['拍摄对象'] }}</td>
            <td>{{ photo['拍摄角度'] }}</td>
            <td>{{ photo['比例尺'] }}</td>
            <td>{{ photo['字节核验'] ?? '待核验' }}</td>
            <td>{{ photo['合并角色'] ?? '独立副本' }}</td>
            <td>{{ photo['主件编号'] || '—' }}</td>
            <td class="row-actions">
              <button v-if="photo['字节核验'] === '待核验'" class="link" type="button" :data-testid="`verify-${photo.id}`" @click="verifyPhoto(photo)">核验</button>
              <button v-if="photo['字节核验'] === '无法读取'" class="link" type="button" :data-testid="`replenish-${photo.id}`" @click="replenishPhoto(photo)">补回字节</button>
            </td>
          </tr>
        </tbody>
      </table></div>
      <div class="merge-bar">
        <input v-model="mergeOperator" data-testid="merge-operator" placeholder="经办人" />
        <input v-model="mergeMaster" data-testid="merge-master" placeholder="指定主件编号（可空，默认已核验副本）" />
        <button class="btn primary" type="button" data-testid="submit-merge" :disabled="mergeSelection.length < 2" @click="submitMerge">批量合并</button>
      </div>
      <p v-if="mergeMessage" class="panel-message" data-testid="merge-message">{{ mergeMessage }}</p>

      <h4>案卷取图</h4>
      <div class="merge-bar">
        <input v-model="retrieveNumber" data-testid="retrieve-number" placeholder="底片编号，如 IMG-875A" />
        <button class="btn" type="button" data-testid="submit-retrieve" @click="submitRetrieve">取图</button>
      </div>
      <div v-if="retrieveResult" class="retrieve-result" data-testid="retrieve-result">
        <p :class="retrieveResult.ok ? 'ok-text' : 'error-text'">{{ retrieveResult.message }}</p>
        <ol class="trace-list">
          <li v-for="step in retrieveResult.trace" :key="step['底片编号']">
            {{ step['底片编号'] }}（{{ step['合并角色'] }}／字节{{ step['字节核验'] }}）：{{ step['说明'] }}
          </li>
        </ol>
        <p v-if="retrieveResult.ok && retrieveResult.master" class="master-line">
          实际归档主件：<strong>{{ retrieveResult.master['底片编号'] }}</strong>，字节{{ retrieveResult.master['字节核验'] }}，存储位置 {{ retrieveResult['存储位置'] }}
        </p>
      </div>

      <h4>外业补传扫描</h4>
      <p class="panel-hint">补传登记为同源新副本，核验后方可使用；不会静默替换已审定使用的影像。</p>
      <div class="merge-bar">
        <input v-model="supplementNumber" data-testid="supplement-number" placeholder="同源底片编号" />
        <input v-model="supplementLocation" data-testid="supplement-location" placeholder="存储位置" />
        <input v-model="supplementOperator" data-testid="supplement-operator" placeholder="拍摄人" />
        <button class="btn" type="button" data-testid="submit-supplement" @click="submitSupplement">补传登记</button>
      </div>
      <p v-if="supplementMessage" class="panel-message" data-testid="supplement-message">{{ supplementMessage }}</p>
    </section>

    <!-- 案卷取图与归档 (feature_record) -->
    <section v-if="meta.key === 'feature_record'" class="viz-section">
      <h3>案卷取图与归档</h3>
      <p class="panel-hint">案卷引用的旧底片编号沿转承链解析到当前归档主件；取图与归档共用底片合并处置单。</p>
      <div class="feature-pick">
        <button v-for="feat in rows" :key="String(feat.id)" class="btn ghost" type="button" :data-testid="`feature-media-${feat.id}`" @click="loadFeatureMedia(Number(feat.id))">
          {{ feat['遗迹编号'] }}
        </button>
      </div>
      <div v-if="featureMedia" class="feature-media" data-testid="feature-media">
        <h4>{{ featureMedia.feature['遗迹编号'] }} 引用照片</h4>
        <p v-if="!featureMedia.references.length" class="panel-hint">该案卷未登记引用照片。</p>
        <div v-for="ref in featureMedia.references" :key="ref['编号']" class="reference-card">
          <p>
            <strong>{{ ref['编号'] }}</strong>
            <span :class="ref['可取图'] ? 'ok-text' : 'error-text'">{{ ref['message'] }}</span>
          </p>
          <ol class="trace-list">
            <li v-for="step in ref['trace']" :key="step['底片编号']">
              {{ step['底片编号'] }}（{{ step['合并角色'] }}／字节{{ step['字节核验'] }}）：{{ step['说明'] }}
            </li>
          </ol>
          <p v-if="ref['可取图']" class="master-line">
            实际归档主件：<strong>{{ ref['主件编号'] }}</strong>，存储位置 {{ ref['存储位置'] }}
            <button class="link" type="button" :data-testid="`archive-${ref['编号']}`" @click="archiveImage(ref['编号'])">办理归档</button>
          </p>
        </div>
        <h4>底片合并处置单</h4>
        <p v-if="!featureMedia.dispositions.length" class="panel-hint">暂无涉及该案卷的处置单。</p>
        <div v-for="order in featureMedia.dispositions" :key="order['id']" class="disposition-line">
          {{ order['处置单号'] }}：{{ order['合并副本'] }} → 主件 {{ order['主件编号'] }}
          ［{{ order['status'] }}］{{ order['处置方式'] }}
          <span v-if="order['转承关系']">，转承 {{ order['转承关系'] }}</span>
        </div>
        <p v-if="featureMediaMessage" class="panel-message">{{ featureMediaMessage }}</p>
      </div>
    </section>

    <p class="status-legend">
      <span v-for="item in statusSummary" :key="item.status" class="legend-item">{{ item.status }}：{{ item.count }}</span>
    </p>

    <form class="filter-bar" @submit.prevent="reload">
      <label v-for="field in filterFields" :key="field" class="filter-item">
        <span>{{ field }}</span>
        <input v-model="filters[field]" :data-testid="`filter-${field}`" :placeholder="`按${field}检索`" />
      </label>
      <button class="btn" data-testid="query" type="submit">查询</button>
      <button class="btn ghost" data-testid="reset" type="button" @click="resetFilters">重置条件</button>
    </form>

    <div class="table-scroll"><table class="data-table">
      <thead>
        <tr>
          <th v-for="column in meta.fields" :key="column">{{ column }}</th>
          <th>当前状态</th>
          <th>可执行动作</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="row in rows" :key="String(row.id)" :data-testid="`row-${row.id}`" :data-status="String(row.status)">
          <td v-for="column in meta.fields" :key="column">{{ row[column] ?? '—' }}</td>
          <td>{{ row.status }}</td>
          <td class="row-actions">
            <button v-for="action in meta.actions" :key="action" class="link" type="button" :data-testid="`action-${row.id}-${action}`" @click="runAction(action, row)">{{ action }}</button>
          </td>
        </tr>
        <tr v-if="!rows.length">
          <td :colspan="meta.fields.length + 2" class="empty-state">暂无{{ meta.name }}数据，可先登记{{ meta.entity }}</td>
        </tr>
      </tbody>
    </table></div>

    <div v-if="showCreate" class="modal-backdrop" data-testid="create-modal">
      <form class="modal" @submit.prevent="submitCreate">
        <h3>登记{{ meta.entity }}</h3>
        <label v-for="field in meta.fields" :key="field" class="create-field">
          <span>{{ field }}</span>
          <input v-model="createValues[field]" :data-testid="`create-${field}`" :required="meta.fields.slice(0, 3).includes(field)" />
        </label>
        <div class="page-actions">
          <button class="btn" type="button" @click="showCreate = false">取消</button>
          <button class="btn primary" data-testid="submit-create" type="submit" :disabled="creating">{{ creating ? '提交中…' : '确认登记' }}</button>
        </div>
      </form>
    </div>

    <footer class="page-foot">
      <span>共 {{ total }} 条{{ meta.name }}记录</span>
      <span v-if="errorMessage" class="error-text">{{ errorMessage }}</span>
    </footer>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import {
  archiveFeatureImage,
  createEntry,
  downloadEntries,
  fetchFeatureMedia,
  fetchRestorationProgress,
  fetchStratumProfile,
  fetchTrenchGrid,
  listEntries,
  mergeNegatives,
  moduleMeta,
  replenishNegative,
  retrieveNegative,
  runAction as applyAction,
  supplementNegative,
  verifyNegative,
} from '@/api/backend-service'
import type { EntryRow } from '@/data/types'

const props = defineProps<{ moduleKey: string }>()
const meta = moduleMeta(props.moduleKey)
const rows = ref<EntryRow[]>([])
const total = ref(0)
const errorMessage = ref('')
const filters = ref<Record<string, string>>({})
const filterFields = meta.fields.slice(0, 3)
const showCreate = ref(false)
const creating = ref(false)
const createValues = ref<Record<string, string>>({})

// Visualization state
const trenchGrid = ref<any[]>([])
const stratumProfile = ref<any[]>([])
const restorationData = ref<any>()

// 底片合并处置台状态
const mergeSelection = ref<number[]>([])
const mergeOperator = ref('')
const mergeMaster = ref('')
const mergeMessage = ref('')
const retrieveNumber = ref('')
const retrieveResult = ref<any>(null)
const supplementNumber = ref('')
const supplementLocation = ref('')
const supplementOperator = ref('')
const supplementMessage = ref('')

// 案卷取图与归档状态
const featureMedia = ref<any>(null)
const featureMediaMessage = ref('')
const featureMediaId = ref(0)

async function submitMerge() {
  mergeMessage.value = ''
  try {
    const result = await mergeNegatives(mergeSelection.value, mergeOperator.value, mergeMaster.value)
    mergeMessage.value = result.message
    if (result.ok) {
      mergeSelection.value = []
      mergeMaster.value = ''
      await reload()
    }
  } catch (error) { mergeMessage.value = error instanceof Error ? error.message : '合并提交失败' }
}

async function submitRetrieve() {
  retrieveResult.value = null
  if (!retrieveNumber.value.trim()) return
  try { retrieveResult.value = await retrieveNegative(retrieveNumber.value.trim()) }
  catch (error) { retrieveResult.value = { ok: false, message: error instanceof Error ? error.message : '取图失败', trace: [] } }
}

async function submitSupplement() {
  supplementMessage.value = ''
  try {
    const result = await supplementNegative(supplementNumber.value.trim(), supplementLocation.value.trim(), supplementOperator.value.trim())
    supplementMessage.value = result.message
    if (result.ok) await reload()
  } catch (error) { supplementMessage.value = error instanceof Error ? error.message : '补传登记失败' }
}

async function verifyPhoto(photo: EntryRow) {
  mergeMessage.value = ''
  try {
    const result = await verifyNegative(Number(photo.id), mergeOperator.value)
    mergeMessage.value = result.message
    if (result.ok) await reload()
  } catch (error) { mergeMessage.value = error instanceof Error ? error.message : '核验失败' }
}

async function replenishPhoto(photo: EntryRow) {
  mergeMessage.value = ''
  try {
    const result = await replenishNegative(Number(photo.id), mergeOperator.value)
    mergeMessage.value = result.message
    if (result.ok) await reload()
  } catch (error) { mergeMessage.value = error instanceof Error ? error.message : '补回失败' }
}

async function loadFeatureMedia(featureId: number) {
  featureMediaMessage.value = ''
  featureMediaId.value = featureId
  try { featureMedia.value = await fetchFeatureMedia(featureId) }
  catch (error) {
    featureMedia.value = null
    featureMediaMessage.value = error instanceof Error ? error.message : '案卷媒体读取失败'
  }
}

async function archiveImage(number: string) {
  featureMediaMessage.value = ''
  try {
    const result = await archiveFeatureImage(featureMediaId.value, number, mergeOperator.value)
    featureMediaMessage.value = result.message
    if (result.ok) {
      await loadFeatureMedia(featureMediaId.value)
      await reload()
    }
  } catch (error) { featureMediaMessage.value = error instanceof Error ? error.message : '归档失败' }
}

const stats = computed(() => [
  { label: meta.metrics[0], value: total.value },
  { label: meta.metrics[1], value: rows.value.filter((row) => row.status === meta.statuses[1]).length },
  { label: meta.metrics[2], value: rows.value.filter((row) => row.status === (meta.statuses.includes('已确认') ? '已确认' : meta.statuses[meta.statuses.length - 1])).length },
])
const statusSummary = computed(() =>
  meta.statuses.map((status) => ({ status, count: rows.value.filter((row) => String(row.status) === status).length })),
)

function resetFilters() {
  filters.value = {}
  void reload()
}

async function exportRows() {
  errorMessage.value = ''
  try { await downloadEntries(meta.key, filters.value) }
  catch (error) { errorMessage.value = error instanceof Error ? error.message : '导出失败' }
}

function openCreate() {
  createValues.value = Object.fromEntries(meta.fields.map((field) => [field, '']))
  errorMessage.value = ''
  showCreate.value = true
}

async function submitCreate() {
  creating.value = true
  errorMessage.value = ''
  try {
    const result = await createEntry(meta.key, createValues.value)
    if (!result.ok) throw new Error(result.message)
    showCreate.value = false
    await reload()
    loadVizData()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '登记失败'
  } finally { creating.value = false }
}

async function runAction(action: string, row: EntryRow) {
  errorMessage.value = ''
  try {
    const result = await applyAction(meta.key, Number(row.id), action)
    if (!result.ok) throw new Error(result.message)
    await reload()
    loadVizData()
  } catch (error) { errorMessage.value = error instanceof Error ? error.message : '操作失败' }
}

let requestNumber = 0
async function reload() {
  const current = ++requestNumber
  errorMessage.value = ''
  try {
    const payload = await listEntries(meta.key, filters.value)
    if (current !== requestNumber) return
    rows.value = payload.items
    total.value = payload.total
  } catch (error) {
    if (current === requestNumber) errorMessage.value = error instanceof Error ? error.message : '业务列表读取失败'
  }
}

async function loadVizData() {
  try {
    if (meta.key === 'trench_layout') {
      const d = await fetchTrenchGrid()
      trenchGrid.value = d.grid || []
    }
    if (meta.key === 'stratum_record') {
      const d = await fetchStratumProfile()
      stratumProfile.value = d.profile || []
    }
    if (meta.key === 'restoration_record') {
      restorationData.value = await fetchRestorationProgress()
    }
  } catch { /* silently ignore viz load failures */ }
}

watch(() => props.moduleKey, () => {
  trenchGrid.value = []
  stratumProfile.value = []
  restorationData.value = undefined
  mergeSelection.value = []
  mergeMessage.value = ''
  retrieveResult.value = null
  supplementMessage.value = ''
  featureMedia.value = null
  featureMediaMessage.value = ''
  void reload()
  void loadVizData()
})

onMounted(() => {
  void reload()
  void loadVizData()
})
</script>

<style scoped>
.viz-section { margin: 16px 0; padding: 16px; background: #f8f9fa; border-radius: 8px; border: 1px solid #e0e0e0; }
.viz-section h3 { margin: 0 0 12px; font-size: 15px; color: #333; }

/* Trench Grid */
.trench-grid { display: flex; flex-wrap: wrap; gap: 8px; min-height: 60px; }
.trench-cell { width: 100px; height: 80px; border-radius: 6px; display: flex; flex-direction: column; align-items: center; justify-content: center; font-size: 11px; cursor: default; transition: transform 0.15s; border: 2px solid transparent; }
.trench-cell:hover { transform: scale(1.05); }
.cell-code { font-weight: 700; font-size: 12px; }
.cell-strata { font-size: 10px; margin-top: 4px; color: #666; }
.status-待布设 { background: #fce4ec; border-color: #f48fb1; }
.status-已布设 { background: #e8f5e9; border-color: #a5d6a7; }
.status-发掘中 { background: #fff3e0; border-color: #ffcc80; }
.status-已发掘 { background: #e3f2fd; border-color: #90caf9; }

/* Stratum Column */
.stratum-column { display: flex; flex-direction: column-reverse; gap: 2px; min-width: 300px; }
.stratum-layer { padding: 6px 10px; border-radius: 4px; border-left: 4px solid #8d6e63; background: linear-gradient(to right, #efebe9, #fff); min-height: 50px; display: flex; flex-direction: column; gap: 2px; }
.stratum-layer:nth-child(odd) { background: linear-gradient(to right, #d7ccc8, #fff); }
.layer-header { display: flex; justify-content: space-between; align-items: center; }
.layer-header strong { font-size: 13px; color: #4e342e; }
.layer-thickness { font-size: 11px; color: #8d6e63; }
.layer-detail { display: flex; gap: 12px; font-size: 10px; color: #666; }
.layer-status { font-size: 10px; color: #1976d2; }
.已记录 { color: #388e3c !important; }
.已复核 { color: #1565c0 !important; }
.需补充 { color: #e65100 !important; }

/* Restoration Dashboard */
.restoration-dashboard { display: flex; flex-direction: column; gap: 12px; }
.resto-stats { display: flex; gap: 12px; flex-wrap: wrap; }
.resto-stat { padding: 8px 14px; background: #fff; border-radius: 6px; border: 1px solid #ddd; display: flex; flex-direction: column; align-items: center; min-width: 80px; }
.resto-stat span { font-size: 11px; color: #888; }
.resto-stat strong { font-size: 20px; color: #333; margin-top: 2px; }
.resto-stat strong.in-progress { color: #ff9800; }
.resto-stat strong.completed { color: #4caf50; }
.resto-stat strong.redo { color: #f44336; }
.resto-stat strong.alert { color: #e91e63; }
.progress-bar-wrap { display: flex; align-items: center; gap: 10px; }
.progress-bar { flex: 1; background: #e0e0e0; border-radius: 10px; height: 16px; overflow: hidden; }
.progress-fill { height: 100%; background: linear-gradient(90deg, #66bb6a, #43a047); border-radius: 10px; transition: width 0.4s ease; }
.progress-label { font-size: 12px; color: #666; white-space: nowrap; }
.resto-list { display: flex; flex-direction: column; gap: 4px; max-height: 200px; overflow-y: auto; }
.resto-item { display: flex; gap: 10px; padding: 4px 8px; font-size: 12px; border-radius: 4px; align-items: center; }
.s-修复中 { background: #fff8e1; }
.s-已修复 { background: #e8f5e9; }
.s-待修复 { background: #fafafa; }
.s-需重做 { background: #fce4ec; }
.ri-object { font-weight: 600; min-width: 100px; }
.ri-type { color: #888; min-width: 60px; }
.ri-method { color: #555; flex: 1; }
.ri-status { font-size: 11px; color: #1976d2; }

/* 底片合并处置台 / 案卷取图 */
.panel-hint { margin: 4px 0 10px; font-size: 12px; color: #777; }
.merge-table th, .merge-table td { font-size: 12px; }
.merge-bar { display: flex; gap: 8px; margin: 10px 0; flex-wrap: wrap; }
.merge-bar input { flex: 1; min-width: 160px; padding: 6px 8px; border: 1px solid #ccc; border-radius: 4px; font-size: 13px; }
.panel-message { margin: 6px 0; font-size: 13px; color: #1565c0; }
.retrieve-result, .reference-card { margin: 8px 0; padding: 10px 12px; background: #fff; border: 1px solid #e0e0e0; border-radius: 6px; }
.trace-list { margin: 6px 0; padding-left: 20px; font-size: 12px; color: #555; }
.trace-list li { margin: 2px 0; }
.master-line { margin: 6px 0 0; font-size: 13px; color: #2e7d32; }
.ok-text { color: #2e7d32; }
.error-text { color: #c62828; }
.feature-pick { display: flex; gap: 6px; flex-wrap: wrap; margin-bottom: 10px; }
.feature-media h4, .viz-section h4 { margin: 14px 0 6px; font-size: 14px; color: #333; }
.disposition-line { padding: 4px 0; font-size: 12px; color: #555; border-bottom: 1px dashed #e0e0e0; }
</style>