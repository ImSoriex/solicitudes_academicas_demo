<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import CoordinatorPagination from '../components/coordinator/CoordinatorPagination.vue'
import CoordinatorSplitView from '../components/coordinator/CoordinatorSplitView.vue'
import CoordinatorTableView from '../components/coordinator/CoordinatorTableView.vue'
import CoordinatorToolbar from '../components/coordinator/CoordinatorToolbar.vue'
import { stateFilters } from '../caseLabels'
import { useCatalogStore } from '../stores/catalog'
import { useRequestsStore } from '../stores/requests'
import { useSessionStore } from '../stores/session'

const route = useRoute()
const router = useRouter()
const catalog = useCatalogStore()
const requests = useRequestsStore()
const session = useSessionStore()

const catalogError = ref('')
const error = ref('')
const loading = ref(false)
const searchDraft = ref(queryString(route.query.q))
let debounceTimer
let loadSequence = 0

const validStates = new Set(stateFilters.map((filter) => filter[0]).filter(Boolean))
const validAssignmentScopes = new Set(['MIOS', 'SIN_ASIGNAR', 'TODOS'])

const viewMode = computed(() => (
  queryString(route.query.view) === 'split' ? 'split' : 'table'
))
const estado = computed(() => {
  const value = queryString(route.query.estado)
  return validStates.has(value) ? value : ''
})
const courseId = computed(() => positiveInteger(route.query.curso_id))
const searchQuery = computed(() => queryString(route.query.q).trim())
const page = computed(() => positiveInteger(route.query.page) || 1)
const pageSize = computed(() => {
  const value = positiveInteger(route.query.page_size) || 25
  return Math.min(value, 100)
})
const selectedCaseId = computed(() => positiveInteger(route.query.caso))
const assignmentScope = computed(() => {
  const value = queryString(route.query.asignacion)
  if (validAssignmentScopes.has(value)) return value
  return session.user?.es_coordinador ? 'TODOS' : 'MIOS'
})
const onlyNovelty = computed(() => queryString(route.query.novedades) === '1')
const inboxOrder = computed(() => (
  queryString(route.query.orden) === 'NOVEDAD_RECIENTE'
    ? 'NOVEDAD_RECIENTE'
    : 'ACTUALIZACION'
))
const selectedIdInPage = computed(() => (
  requests.coordinatorItems.some((item) => item.id === selectedCaseId.value)
    ? selectedCaseId.value
    : undefined
))

const requestKey = computed(() => JSON.stringify({
  courseId: courseId.value,
  estado: estado.value,
  page: page.value,
  pageSize: pageSize.value,
  q: searchQuery.value,
  assignmentScope: assignmentScope.value,
  onlyNovelty: onlyNovelty.value,
  inboxOrder: inboxOrder.value,
}))

watch(viewMode, async (value) => {
  if (
    value === 'split'
    && !selectedIdInPage.value
    && requests.coordinatorItems.length
  ) {
    await updateQuery(
      { caso: requests.coordinatorItems[0].id },
      { replace: true },
    )
  }
})

watch(searchQuery, (value) => {
  if (searchDraft.value !== value) searchDraft.value = value
})

watch(searchDraft, (value) => {
  clearTimeout(debounceTimer)
  if (value.trim() === searchQuery.value) return
  debounceTimer = setTimeout(() => {
    updateFilters({ q: value.trim() })
  }, 350)
})

watch(
  requestKey,
  () => loadInbox(),
  { immediate: true },
)

onMounted(async () => {
  try {
    await catalog.load()
  } catch (exception) {
    catalogError.value = exception instanceof Error
      ? exception.message
      : 'No se pudo cargar el catálogo de materias'
  }
})

onBeforeUnmount(() => clearTimeout(debounceTimer))

function queryString(value) {
  if (Array.isArray(value)) return value[0] || ''
  return typeof value === 'string' ? value : ''
}

function positiveInteger(value) {
  const parsed = Number.parseInt(queryString(value), 10)
  return Number.isInteger(parsed) && parsed > 0 ? parsed : undefined
}

function cleanQuery(query) {
  return Object.fromEntries(
    Object.entries(query).filter(([, value]) => (
      value !== undefined && value !== null && value !== ''
    )),
  )
}

function updateQuery(changes, { replace = false } = {}) {
  const query = cleanQuery({ ...route.query, ...changes })
  const navigation = replace ? router.replace : router.push
  return navigation({ query })
}

function updateFilters(changes) {
  return updateQuery({ ...changes, page: 1, caso: undefined })
}

async function loadInbox() {
  const sequence = ++loadSequence
  loading.value = true
  error.value = ''

  try {
    const data = await requests.loadCoordinatorInbox({
      page: page.value,
      page_size: pageSize.value,
      estado: estado.value || undefined,
      curso_id: courseId.value,
      q: searchQuery.value || undefined,
      asignacion: assignmentScope.value,
      con_novedades: onlyNovelty.value || undefined,
      orden: inboxOrder.value,
    })
    if (sequence !== loadSequence) return

    if (viewMode.value === 'split') {
      const selectedIsValid = data.items.some(
        (item) => item.id === selectedCaseId.value,
      )
      if (!selectedIsValid) {
        await updateQuery(
          { caso: data.items[0]?.id },
          { replace: true },
        )
      }
    }
  } catch (exception) {
    if (sequence !== loadSequence) return
    error.value = exception instanceof Error
      ? exception.message
      : 'No se pudo cargar la bandeja'
  } finally {
    if (sequence === loadSequence) loading.value = false
  }
}

function changeView(value) {
  updateQuery({ view: value })
}

function changePage(value) {
  updateQuery({ page: value, caso: undefined })
}

function changePageSize(value) {
  updateQuery({ page: 1, page_size: value, caso: undefined })
}

function selectTableCase(id) {
  router.push(`/solicitudes/${id}`)
}

function selectPanelCase(id) {
  updateQuery({ caso: id })
}

function backToList() {
  updateQuery({ caso: undefined }, { replace: true })
}
</script>

<template>
  <section>
    <div class="mb-4">
      <h1 class="h2 mb-1">Bandeja de coordinación</h1>
      <p class="text-body-secondary mb-0">
        Casos de las unidades académicas para las que tienes acceso vigente.
      </p>
    </div>

    <CoordinatorToolbar
      :courses="catalog.courses"
      :course-id="courseId"
      :estado="estado"
      :search="searchDraft"
      :view="viewMode"
      :assignment-scope="assignmentScope"
      :only-novelty="onlyNovelty"
      :order="inboxOrder"
      @update:course-id="updateFilters({ curso_id: $event })"
      @update:estado="updateFilters({ estado: $event })"
      @update:search="searchDraft = $event"
      @update:view="changeView"
      @update:assignment-scope="updateFilters({ asignacion: $event })"
      @update:only-novelty="updateFilters({ novedades: $event ? '1' : undefined })"
      @update:order="updateFilters({ orden: $event })"
    />

    <div v-if="catalogError" class="alert alert-warning mt-3" role="alert">
      {{ catalogError }}
    </div>

    <div class="mt-3">
      <CoordinatorTableView
        v-if="viewMode === 'table'"
        :error="error"
        :items="requests.coordinatorItems"
        :loading="loading"
        @select="selectTableCase"
      />

      <CoordinatorSplitView
        v-else
        :error="error"
        :items="requests.coordinatorItems"
        :loading="loading"
        :selected-id="selectedIdInPage"
        @back-to-list="backToList"
        @case-updated="loadInbox"
        @select="selectPanelCase"
      />
    </div>

    <div class="mt-3">
      <CoordinatorPagination
        :loading="loading"
        :page="requests.coordinatorPagination.page"
        :page-size="requests.coordinatorPagination.page_size"
        :pages="requests.coordinatorPagination.pages"
        :total="requests.coordinatorPagination.total"
        @update:page="changePage"
        @update:page-size="changePageSize"
      />
    </div>
  </section>
</template>
