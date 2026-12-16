<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { api } from '../api'
import { useSessionStore } from '../stores/session'

const session = useSessionStore()
const dimensions = ref({
  periodos: [],
  colegios: [],
  unidades: [],
  cursos: [],
  estados: [],
  resultados: [],
  fuentes: [],
})
const dashboard = ref(null)
const exportHistory = ref([])
const loading = ref(true)
const exporting = ref(false)
const error = ref('')
const downloadMessage = ref('')

const filters = reactive({
  periodo_id: '',
  colegio_id: '',
  unidad_id: '',
  curso_id: '',
  estado: '',
  resultado: '',
  fuente: '',
  creado_desde: '',
  creado_hasta: '',
})
const exportOptions = reactive({
  tipo: 'ANALITICA',
  incluir_identidades: false,
})

const visibleUnits = computed(() => {
  if (!filters.colegio_id) return dimensions.value.unidades
  return dimensions.value.unidades.filter(
    (item) => String(item.padre_id) === String(filters.colegio_id),
  )
})
const visibleCourses = computed(() => {
  if (!filters.unidad_id) return dimensions.value.cursos
  return dimensions.value.cursos.filter(
    (item) => String(item.padre_id) === String(filters.unidad_id),
  )
})

const cards = computed(() => {
  const values = dashboard.value?.indicadores
  if (!values) return []
  return [
    ['solicitudes', 'Casos', values.solicitudes],
    ['estudiantes_distintos', 'Estudiantes distintos', values.estudiantes_distintos],
    ['demandas_distintas', 'Demandas distintas', values.demandas_distintas],
    ['abiertas', 'Casos abiertos', values.abiertas],
    ['cerradas', 'Casos cerrados', values.cerradas],
    ['exitos_reportados', 'Éxitos reportados', values.exitos_reportados],
    ['no_resueltas', 'No resueltas', values.no_resueltas],
    ['desistimientos', 'Desistimientos', values.desistimientos],
  ]
})

function compactFilters() {
  return Object.fromEntries(
    Object.entries(filters).filter(([, value]) => value !== '' && value != null),
  )
}

function label(value) {
  return String(value || 'SIN_REGISTRAR').replaceAll('_', ' ').toLowerCase()
}

function number(value) {
  return new Intl.NumberFormat('es-EC', { maximumFractionDigits: 2 }).format(value ?? 0)
}

async function loadDashboard() {
  loading.value = true
  error.value = ''
  try {
    const response = await api.get('/analitica/dashboard', { params: compactFilters() })
    dashboard.value = response.data
  } catch (requestError) {
    error.value = requestError.message
  } finally {
    loading.value = false
  }
}

async function loadHistory() {
  if (!session.user?.puede_exportar_analitica) return
  const response = await api.get('/analitica/exportaciones')
  exportHistory.value = response.data
}

function resetFilters() {
  Object.keys(filters).forEach((key) => { filters[key] = '' })
  loadDashboard()
}

function onCollegeChange() {
  if (!visibleUnits.value.some((item) => String(item.id) === String(filters.unidad_id))) {
    filters.unidad_id = ''
    filters.curso_id = ''
  }
}

function onUnitChange() {
  if (!visibleCourses.value.some((item) => String(item.id) === String(filters.curso_id))) {
    filters.curso_id = ''
  }
}

function onExportTypeChange() {
  if (exportOptions.tipo !== 'AUDITORIA') {
    exportOptions.incluir_identidades = false
  }
}

function filenameFrom(headers) {
  const disposition = headers?.['content-disposition'] || ''
  return disposition.match(/filename="?([^";]+)"?/)?.[1] || 'datos_solicitudes.zip'
}

async function downloadExport() {
  exporting.value = true
  error.value = ''
  downloadMessage.value = ''
  try {
    const response = await api.post(
      '/analitica/exportaciones',
      {
        tipo: exportOptions.tipo,
        incluir_identidades: exportOptions.incluir_identidades,
        filtros: compactFilters(),
      },
      { responseType: 'blob' },
    )
    const blob = response.data instanceof Blob
      ? response.data
      : new Blob([response.data], { type: 'application/zip' })
    const filename = filenameFrom(response.headers)
    if (typeof URL.createObjectURL === 'function') {
      const href = URL.createObjectURL(blob)
      const anchor = document.createElement('a')
      anchor.href = href
      anchor.download = filename
      anchor.click()
      URL.revokeObjectURL(href)
    }
    downloadMessage.value = `Paquete ${filename} generado y registrado.`
    await loadHistory()
  } catch (requestError) {
    error.value = requestError.message
  } finally {
    exporting.value = false
  }
}

onMounted(async () => {
  try {
    const response = await api.get('/analitica/dimensiones')
    dimensions.value = response.data
    await Promise.all([loadDashboard(), loadHistory()])
  } catch (requestError) {
    error.value = requestError.message
    loading.value = false
  }
})
</script>

<template>
  <section class="analytics-page py-4">
    <div class="d-flex flex-wrap justify-content-between align-items-start gap-3 mb-4">
      <div>
        <p class="eyebrow mb-1">Vista institucional autorizada</p>
        <h1 class="h3 mb-2">Analítica de solicitudes</h1>
        <p class="text-secondary mb-0">
          Los indicadores se calculan desde PostgreSQL. Las alternativas no se cuentan como casos nuevos.
        </p>
      </div>
      <span class="badge text-bg-light border px-3 py-2">Datos sintéticos de demostración</span>
    </div>

    <form class="card border-0 shadow-sm mb-4" aria-label="Filtros institucionales" @submit.prevent="loadDashboard">
      <div class="card-body">
        <div class="d-flex justify-content-between align-items-center mb-3">
          <h2 class="h5 mb-0">Universo de análisis</h2>
          <button class="btn btn-sm btn-link text-secondary" type="button" @click="resetFilters">
            Limpiar filtros
          </button>
        </div>
        <div class="row g-3">
          <div class="col-md-3">
            <label class="form-label" for="analytics-period">Periodo</label>
            <select id="analytics-period" v-model="filters.periodo_id" class="form-select">
              <option value="">Todos</option>
              <option v-for="item in dimensions.periodos" :key="item.id" :value="item.id">
                {{ item.codigo }} · {{ item.nombre }}
              </option>
            </select>
          </div>
          <div class="col-md-3">
            <label class="form-label" for="analytics-college">Colegio</label>
            <select
              id="analytics-college"
              v-model="filters.colegio_id"
              class="form-select"
              @change="onCollegeChange"
            >
              <option value="">Todos</option>
              <option v-for="item in dimensions.colegios" :key="item.id" :value="item.id">
                {{ item.codigo }} · {{ item.nombre }}
              </option>
            </select>
          </div>
          <div class="col-md-3">
            <label class="form-label" for="analytics-unit">Unidad</label>
            <select
              id="analytics-unit"
              v-model="filters.unidad_id"
              class="form-select"
              @change="onUnitChange"
            >
              <option value="">Todas</option>
              <option v-for="item in visibleUnits" :key="item.id" :value="item.id">
                {{ item.codigo }} · {{ item.nombre }}
              </option>
            </select>
          </div>
          <div class="col-md-3">
            <label class="form-label" for="analytics-course">Curso</label>
            <select id="analytics-course" v-model="filters.curso_id" class="form-select">
              <option value="">Todos</option>
              <option v-for="item in visibleCourses" :key="item.id" :value="item.id">
                {{ item.codigo }} · {{ item.nombre }}
              </option>
            </select>
          </div>
          <div class="col-md-3">
            <label class="form-label" for="analytics-status">Estado</label>
            <select id="analytics-status" v-model="filters.estado" class="form-select">
              <option value="">Todos</option>
              <option v-for="item in dimensions.estados" :key="item" :value="item">
                {{ label(item) }}
              </option>
            </select>
          </div>
          <div class="col-md-3">
            <label class="form-label" for="analytics-result">Resultado</label>
            <select id="analytics-result" v-model="filters.resultado" class="form-select">
              <option value="">Todos</option>
              <option v-for="item in dimensions.resultados" :key="item" :value="item">
                {{ label(item) }}
              </option>
            </select>
          </div>
          <div class="col-md-3">
            <label class="form-label" for="analytics-source">Fuente del resultado</label>
            <select id="analytics-source" v-model="filters.fuente" class="form-select">
              <option value="">Todas</option>
              <option v-for="item in dimensions.fuentes" :key="item" :value="item">
                {{ label(item) }}
              </option>
            </select>
          </div>
          <div class="col-md-3">
            <label class="form-label" for="analytics-from">Creada desde</label>
            <input id="analytics-from" v-model="filters.creado_desde" class="form-control" type="date">
          </div>
          <div class="col-md-3">
            <label class="form-label" for="analytics-to">Creada hasta</label>
            <input id="analytics-to" v-model="filters.creado_hasta" class="form-control" type="date">
          </div>
        </div>
        <button class="btn btn-danger mt-3" type="submit" :disabled="loading">
          {{ loading ? 'Consultando…' : 'Aplicar filtros' }}
        </button>
      </div>
    </form>

    <div v-if="error" class="alert alert-danger" role="alert">{{ error }}</div>
    <div v-if="loading && !dashboard" class="text-center py-5" aria-live="polite">Cargando indicadores…</div>

    <template v-if="dashboard">
      <div class="row g-3 mb-4">
        <div v-for="card in cards" :key="card[0]" class="col-6 col-lg-3">
          <article class="card analytics-metric h-100 border-0 shadow-sm">
            <div class="card-body">
              <p class="text-secondary small mb-1">{{ card[1] }}</p>
              <p class="display-6 fw-semibold mb-1">{{ number(card[2]) }}</p>
              <small v-if="dashboard.definiciones[card[0]]" class="text-secondary">
                {{ dashboard.definiciones[card[0]] }}
              </small>
            </div>
          </article>
        </div>
      </div>
      <p class="small text-secondary text-end mb-3">
        Corte de consulta: {{ new Date(dashboard.generado_en).toLocaleString('es-EC') }}.
      </p>

      <div class="row g-4 mb-4">
        <div class="col-lg-7">
          <section class="card border-0 shadow-sm h-100">
            <div class="card-body">
              <h2 class="h5">Cursos con más solicitudes</h2>
              <div class="table-responsive">
                <table class="table align-middle mb-0">
                  <thead>
                    <tr>
                      <th>Curso</th>
                      <th class="text-end">Casos</th>
                      <th class="text-end">Estudiantes</th>
                      <th class="text-end">Abiertos</th>
                      <th class="text-end">Éxitos reportados</th>
                    </tr>
                  </thead>
                  <tbody>
                    <tr v-for="item in dashboard.cursos_con_mas_solicitudes" :key="item.curso_id">
                      <td><strong>{{ item.codigo }}</strong><br><small>{{ item.nombre }}</small></td>
                      <td class="text-end">{{ number(item.solicitudes) }}</td>
                      <td class="text-end">{{ number(item.estudiantes_distintos) }}</td>
                      <td class="text-end">{{ number(item.abiertas) }}</td>
                      <td class="text-end">{{ number(item.exitos_reportados) }}</td>
                    </tr>
                    <tr v-if="!dashboard.cursos_con_mas_solicitudes.length">
                      <td colspan="5" class="text-center text-secondary py-4">Sin datos para estos filtros.</td>
                    </tr>
                  </tbody>
                </table>
              </div>
            </div>
          </section>
        </div>
        <div class="col-lg-5">
          <section class="card border-0 shadow-sm h-100">
            <div class="card-body">
              <h2 class="h5">Distribución por estado</h2>
              <div v-for="item in dashboard.por_estado" :key="item.clave" class="analytics-breakdown mb-3">
                <div class="d-flex justify-content-between gap-3 small mb-1">
                  <span>{{ item.etiqueta }}</span>
                  <strong>{{ number(item.solicitudes) }}</strong>
                </div>
                <div class="progress" role="progressbar" :aria-label="item.etiqueta">
                  <div
                    class="progress-bar bg-danger"
                    :style="{ width: `${dashboard.indicadores.solicitudes ? (item.solicitudes / dashboard.indicadores.solicitudes) * 100 : 0}%` }"
                  />
                </div>
              </div>
              <p v-if="dashboard.indicadores.promedio_horas_resolucion != null" class="small text-secondary mt-4 mb-0">
                Tiempo promedio hasta cierre: <strong>{{ number(dashboard.indicadores.promedio_horas_resolucion) }} horas</strong>.
              </p>
            </div>
          </section>
        </div>
      </div>
    </template>

    <section v-if="session.user?.puede_exportar_analitica" class="card border-0 shadow-sm mb-4">
      <div class="card-body">
        <div class="row g-4 align-items-end">
          <div class="col-lg-7">
            <p class="eyebrow mb-1">Descarga auditable</p>
            <h2 class="h5">Paquete de datos fuente</h2>
            <p class="text-secondary mb-0">
              Un ZIP con tablas granulares, metadatos, diccionario y hashes. Tú decides después cómo agruparlas.
            </p>
          </div>
          <div class="col-sm-6 col-lg-2">
            <label class="form-label" for="export-type">Modalidad</label>
            <select
              id="export-type"
              v-model="exportOptions.tipo"
              class="form-select"
              @change="onExportTypeChange"
            >
              <option value="ANALITICA">Analítica</option>
              <option v-if="session.user?.puede_exportar_auditoria" value="AUDITORIA">Auditoría</option>
            </select>
          </div>
          <div class="col-sm-6 col-lg-3">
            <button class="btn btn-dark w-100" type="button" :disabled="exporting" @click="downloadExport">
              <i class="fa-solid fa-file-zipper me-2" />
              {{ exporting ? 'Generando…' : 'Descargar universo filtrado' }}
            </button>
          </div>
        </div>
        <div
          v-if="exportOptions.tipo === 'AUDITORIA' && session.user?.puede_ver_identidades"
          class="form-check mt-3"
        >
          <input id="include-identities" v-model="exportOptions.incluir_identidades" class="form-check-input" type="checkbox">
          <label class="form-check-label" for="include-identities">
            Incluir tabla de correspondencia de identidades (queda registrado)
          </label>
        </div>
        <p v-if="downloadMessage" class="alert alert-success mt-3 mb-0" aria-live="polite">
          {{ downloadMessage }}
        </p>
      </div>
    </section>

    <section v-if="exportHistory.length" class="card border-0 shadow-sm mb-4">
      <div class="card-body">
        <h2 class="h5">Últimas exportaciones propias</h2>
        <div class="table-responsive">
          <table class="table table-sm align-middle mb-0">
            <thead><tr><th>Fecha</th><th>Tipo</th><th>Estado</th><th>Identidades</th><th>SHA-256</th></tr></thead>
            <tbody>
              <tr v-for="item in exportHistory" :key="item.id">
                <td>{{ new Date(item.creado_en).toLocaleString('es-EC') }}</td>
                <td>{{ label(item.tipo) }}</td>
                <td>{{ label(item.estado) }}</td>
                <td>{{ item.incluye_identidades ? 'Sí' : 'No' }}</td>
                <td><code>{{ item.sha256 ? `${item.sha256.slice(0, 12)}…` : 'pendiente' }}</code></td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </section>
  </section>
</template>
