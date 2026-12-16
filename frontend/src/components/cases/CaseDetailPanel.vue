<script setup>
import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue'
import {
  actionLabels,
  humanize,
  pendingLabels,
  stateBadgeClass,
} from '../../caseLabels'
import { useRequestsStore } from '../../stores/requests'
import AcademicScheduleCard from './AcademicScheduleCard.vue'
import AlternativeBuilder from './AlternativeBuilder.vue'
import AlternativeCard from './AlternativeCard.vue'
import AlternativeRequestSummary from './AlternativeRequestSummary.vue'
import CaseActionsAccordion from './CaseActionsAccordion.vue'
import CaseActionForm from './CaseActionForm.vue'
import CaseAssignmentModal from './CaseAssignmentCard.vue'
import RequestedSectionCard from './RequestedSectionCard.vue'

const props = defineProps({
  caseId: {
    type: Number,
    required: true,
  },
  isCoordinator: {
    type: Boolean,
    default: false,
  },
  displayMode: {
    type: String,
    default: 'full',
    validator: (value) => ['full', 'split'].includes(value),
  },
  showMobileBack: {
    type: Boolean,
    default: false,
  },
})

const emit = defineEmits(['back', 'updated'])
const requests = useRequestsStore()

const activeAction = ref('')
const academicContext = ref(null)
const alternatives = ref([])
const alternativesList = ref(null)
const alternativesMaxHeight = ref('')
const assignmentOpen = ref(false)
const actionsCollapsed = ref(false)
const actionError = ref('')
const alternativeRangeSections = ref([])
const detail = ref('')
const events = ref([])
const item = ref(null)
const loadError = ref('')
const loading = ref(false)
const previewSections = ref([])
const result = ref('')
const resultSource = ref('')
let loadSequence = 0
let alternativesResizeObserver = null

const isTerminal = computed(() => (
  ['CERRADA', 'CANCELADA'].includes(item.value?.estado)
))
const isSplitView = computed(() => props.displayMode === 'split')
const highlightedActions = computed(() => {
  if (!item.value?.contexto_accion_pendiente || props.isCoordinator) return []
  const actionsByPending = {
    ESTUDIANTE_ACLARAR: ['RESPONDER_ACLARACION'],
    ESTUDIANTE_INSCRIBIR: [
      'REPORTAR_INSCRIPCION_LOGRADA',
      'REPORTAR_PROBLEMA_INSCRIPCION',
    ],
  }
  const candidates = actionsByPending[item.value.accion_pendiente] || []
  return item.value.acciones_disponibles.filter((action) => candidates.includes(action))
})
const remainingActions = computed(() => item.value?.acciones_disponibles.filter(
  (action) => !highlightedActions.value.includes(action),
) || [])
const canCancel = computed(() => (
  !props.isCoordinator && remainingActions.value.includes('CANCELAR')
))
const sideActions = computed(() => remainingActions.value.filter(
  (action) => action !== 'CANCELAR',
))
const hasActiveSideAction = computed(() => sideActions.value.includes(activeAction.value))
const activeActionIsHighlighted = computed(() => (
  highlightedActions.value.includes(activeAction.value)
))
const isPreparingAlternative = computed(() => (
  activeAction.value === 'PROPONER_ALTERNATIVA'
))
const showAlternativeFocus = computed(() => (
  props.isCoordinator && isPreparingAlternative.value
))
const shouldLimitAlternatives = computed(() => (
  !isSplitView.value && alternatives.value.length > 2
))
const pendingContextTitle = computed(() => {
  const titlesByAction = {
    ESTUDIANTE_ACLARAR: 'Coordinación necesita información adicional',
    ESTUDIANTE_INSCRIBIR: 'Debes intentar inscribirte',
    ESTUDIANTE_RESPONDER_ALTERNATIVA: 'Revisa la alternativa propuesta',
    COORDINACION_GESTIONAR: 'Gestión interna pendiente',
  }
  if (item.value?.accion_pendiente === 'COORDINACION_REVISAR') {
    const titlesByEvent = {
      ACLARACION_RESPONDIDA: 'El estudiante respondió la aclaración',
      PROBLEMA_INSCRIPCION_REPORTADO: 'El problema de inscripción continúa',
      CASO_REABIERTO: 'Caso reabierto para revisión',
    }
    return titlesByEvent[item.value.contexto_accion_pendiente?.tipo]
      || 'Información pendiente de revisión'
  }
  return titlesByAction[item.value?.accion_pendiente] || 'Acción pendiente'
})

watch(result, (value) => {
  if (value === 'DESCONOCIDO') resultSource.value = 'SIN_CONFIRMACION'
})

function outerHeight(element) {
  const style = window.getComputedStyle(element)
  return element.getBoundingClientRect().height
    + Number.parseFloat(style.marginTop || 0)
    + Number.parseFloat(style.marginBottom || 0)
}

function updateAlternativesMaxHeight() {
  if (!shouldLimitAlternatives.value || !alternativesList.value) {
    alternativesMaxHeight.value = ''
    return
  }
  const cards = [...alternativesList.value.querySelectorAll('.alternative-card')]
  if (cards.length < 2) return
  const twoCardsHeight = outerHeight(cards[0]) + outerHeight(cards[1])
  alternativesMaxHeight.value = `${Math.ceil(twoCardsHeight + 56)}px`
}

async function configureAlternativesViewport() {
  alternativesResizeObserver?.disconnect()
  alternativesResizeObserver = null
  await nextTick()
  updateAlternativesMaxHeight()
  if (!shouldLimitAlternatives.value || typeof ResizeObserver === 'undefined') return
  alternativesResizeObserver = new ResizeObserver(updateAlternativesMaxHeight)
  const cards = alternativesList.value?.querySelectorAll('.alternative-card') || []
  cards[0] && alternativesResizeObserver.observe(cards[0])
  cards[1] && alternativesResizeObserver.observe(cards[1])
}

watch(
  [() => alternatives.value.length, isSplitView],
  configureAlternativesViewport,
  { flush: 'post' },
)

onBeforeUnmount(() => alternativesResizeObserver?.disconnect())

watch(
  () => props.caseId,
  () => load(),
  { immediate: true },
)

async function load() {
  const sequence = ++loadSequence
  resetForm()
  loading.value = true
  loadError.value = ''
  actionError.value = ''
  item.value = null
  events.value = []
  alternatives.value = []
  academicContext.value = null

  try {
    const data = await requests.loadCase(props.caseId, props.isCoordinator)
    if (sequence !== loadSequence) return
    item.value = data.item
    events.value = data.events
    alternatives.value = data.alternatives || []
    academicContext.value = data.academicContext || null
  } catch (exception) {
    if (sequence !== loadSequence) return
    loadError.value = exception instanceof Error
      ? exception.message
      : 'No se pudo cargar la solicitud'
  } finally {
    if (sequence === loadSequence) loading.value = false
  }
}

function resetForm() {
  activeAction.value = ''
  actionsCollapsed.value = false
  alternativeRangeSections.value = []
  detail.value = ''
  previewSections.value = []
  result.value = ''
  resultSource.value = ''
}

async function chooseAction(action) {
  actionError.value = ''
  if (action === 'TOMAR') {
    await executeAction(action)
    return
  }
  resetForm()
  activeAction.value = action
  if (action === 'PROPONER_ALTERNATIVA') actionsCollapsed.value = true
}

async function executeAction(action = activeAction.value) {
  actionError.value = ''
  try {
    const payload = { version: item.value.version }
    if (action !== 'TOMAR') payload.detalle = detail.value
    if (action === 'CERRAR') {
      payload.resultado = result.value
      payload.fuente_resultado = resultSource.value
    }
    if (action === 'REPORTAR_INSCRIPCION_LOGRADA') payload.resultado = 'LOGRADA'
    if (action === 'REPORTAR_PROBLEMA_INSCRIPCION') payload.resultado = 'PROBLEMA_PERSISTE'

    await requests.performAction(props.caseId, action, payload)
    resetForm()
    await load()
    emit('updated', item.value)
  } catch (exception) {
    actionError.value = exception instanceof Error
      ? exception.message
      : 'No se pudo completar la acción'
  }
}

async function handleAssignment() {
  assignmentOpen.value = false
  await load()
  emit('updated', item.value)
}

function updateAlternativePreview(sections) {
  previewSections.value = sections
}

function updateAlternativeRange(sections) {
  alternativeRangeSections.value = sections
}

async function handleAlternativeUpdated() {
  resetForm()
  await load()
  emit('updated', item.value)
}
</script>

<template>
  <section
    class="case-detail-panel"
    :class="{
      'case-detail-panel-coordinator': isCoordinator,
      'case-detail-panel-split': isSplitView,
      'case-detail-panel-alternative-focus': showAlternativeFocus,
    }"
  >
    <button
      v-if="showMobileBack"
      type="button"
      class="btn btn-outline-secondary btn-sm d-lg-none mb-3"
      @click="emit('back')"
    >
      Volver a la lista
    </button>

    <div v-if="loading" class="d-flex align-items-center gap-2 py-4" role="status">
      <span class="spinner-border spinner-border-sm" aria-hidden="true" />
      Cargando caso…
    </div>

    <div v-else-if="loadError" class="alert alert-danger" role="alert">
      {{ loadError }}
    </div>

    <template v-else-if="item">
      <header class="case-detail-header mb-3">
        <div
          v-if="isTerminal"
          class="case-terminal-status"
          :class="item.estado === 'CERRADA'
            ? 'case-terminal-status-closed'
            : 'case-terminal-status-cancelled'"
          role="status"
        >
          <strong>{{ item.estado === 'CERRADA' ? 'Caso cerrado' : 'Solicitud cancelada' }}</strong>
          <span>Solo lectura</span>
        </div>
        <div class="d-flex flex-wrap align-items-center gap-2">
          <h1 class="h3 mb-0">{{ item.codigo_publico }}</h1>
          <span class="badge" :class="stateBadgeClass(item.estado)">
            {{ humanize(item.estado) }}
          </span>
        </div>
        <div class="case-header-metadata mt-3">
          <div>
            <span>Materia</span>
            <strong>{{ item.curso.codigo }} — {{ item.curso.nombre }}</strong>
            <small>{{ item.periodo.nombre }}</small>
          </div>
          <div v-if="isCoordinator && item.estudiante">
            <span>Estudiante</span>
            <strong>{{ item.estudiante.usuario?.nombre || item.estudiante.nombre_demo }}</strong>
            <small>{{ item.estudiante.codigo_demo }}</small>
          </div>
          <div class="case-responsible-metadata">
            <span>Responsable</span>
            <div class="d-flex flex-wrap align-items-center gap-2">
              <strong>{{ item.responsable?.nombre || 'Sin asignar' }}</strong>
              <button
                v-if="isCoordinator"
                type="button"
                class="btn btn-outline-secondary btn-sm case-assignment-trigger"
                @click="assignmentOpen = true"
              >
                {{ item.responsable ? 'Transferir' : 'Asignar' }}
              </button>
            </div>
            <small>{{ pendingLabels[item.accion_pendiente] || 'Sin acciones pendientes' }}</small>
          </div>
        </div>
      </header>

      <article
        v-if="item.contexto_accion_pendiente && !showAlternativeFocus"
        class="card shadow-sm mb-3 pending-action-card"
        :class="{
          'pending-action-card-internal': item.contexto_accion_pendiente.visibilidad === 'INTERNA',
        }"
      >
        <div class="card-body">
          <h2 class="h5 mb-2">{{ pendingContextTitle }}</h2>
          <blockquote class="pending-action-message preserve-lines mb-2">
            {{ item.contexto_accion_pendiente.detalle }}
          </blockquote>
          <p class="small text-body-secondary mb-3">
            {{ item.contexto_accion_pendiente.autor.nombre }} ·
            {{ new Date(item.contexto_accion_pendiente.creado_en).toLocaleString() }}
            <template v-if="isCoordinator">
              · {{ item.contexto_accion_pendiente.visibilidad === 'INTERNA'
                ? 'Interno'
                : 'Visible al estudiante' }}
            </template>
          </p>
          <div v-if="highlightedActions.length" class="d-flex flex-wrap gap-2">
            <button
              v-for="action in highlightedActions"
              :key="action"
              type="button"
              class="btn btn-primary btn-sm"
              @click="chooseAction(action)"
            >
              {{ actionLabels[action] }}
            </button>
          </div>
          <CaseActionForm
            v-if="activeActionIsHighlighted"
            v-model:detail="detail"
            v-model:result="result"
            v-model:result-source="resultSource"
            :action="activeAction"
            @cancel="resetForm"
            @submit="executeAction()"
          />
        </div>
      </article>

      <div v-if="actionError" class="alert alert-danger" role="alert">{{ actionError }}</div>

      <section
        v-if="alternatives.length && !showAlternativeFocus"
        class="mb-3"
        aria-labelledby="alternatives-title"
      >
        <div class="d-flex flex-wrap align-items-center justify-content-between gap-2 mb-2">
          <h2 id="alternatives-title" class="h5 mb-0">Alternativas</h2>
          <small class="text-body-secondary">
            {{ alternatives.length }} {{ alternatives.length === 1 ? 'propuesta' : 'propuestas' }} ·
            La aceptación no confirma una inscripción.
          </small>
        </div>
        <div
          ref="alternativesList"
          class="case-alternatives-list"
          :class="{ 'case-alternatives-list-limited': shouldLimitAlternatives }"
          :style="alternativesMaxHeight ? { maxHeight: alternativesMaxHeight } : undefined"
          :tabindex="shouldLimitAlternatives ? 0 : undefined"
          :aria-label="shouldLimitAlternatives ? `Lista desplazable de ${alternatives.length} alternativas` : undefined"
        >
          <AlternativeCard
            v-for="alternative in alternatives"
            :key="alternative.id"
            :alternative="alternative"
            :case-item="item"
            :is-coordinator="isCoordinator"
            @updated="handleAlternativeUpdated"
          />
        </div>
      </section>

      <AlternativeRequestSummary
        v-if="showAlternativeFocus"
        :case-item="item"
      />

      <div
        v-if="isCoordinator"
        class="case-workspace case-workspace-coordinator"
        :class="{
          'case-workspace-has-action': hasActiveSideAction,
          'case-workspace-alternative': isPreparingAlternative,
        }"
      >
        <div v-if="!showAlternativeFocus" class="case-column-stack case-expedient-column">
          <section class="card shadow-sm request-explanation-card">
            <div class="card-body">
              <div class="d-flex flex-wrap align-items-center justify-content-between gap-2 mb-2">
                <h2 class="h5 mb-0">Solicitud</h2>
                <small class="text-body-secondary">
                  {{ new Date(item.creado_en).toLocaleString() }}
                </small>
              </div>
              <p class="preserve-lines mb-0">{{ item.explicacion }}</p>
            </div>
          </section>

          <RequestedSectionCard
            v-if="!(isSplitView && isPreparingAlternative)"
            :section="item.seccion_preferida"
            :sections="item.secciones_preferidas || []"
            is-coordinator
          />

          <section v-if="item.resultado" class="card border-success shadow-sm">
            <div class="card-body">
              <h2 class="h5">Resultado</h2>
              <dl class="case-result-grid mb-3">
                <div>
                  <dt>Resultado registrado</dt>
                  <dd>{{ humanize(item.resultado) }}</dd>
                </div>
                <div>
                  <dt>Fuente</dt>
                  <dd>{{ humanize(item.fuente_resultado) }}</dd>
                </div>
              </dl>
              <p class="mb-0 preserve-lines">{{ item.detalle_resultado }}</p>
            </div>
          </section>

          <CaseActionsAccordion
            v-if="isSplitView"
            v-model:collapsed="actionsCollapsed"
            :actions="sideActions"
            :active-action="activeAction"
            :is-terminal="isTerminal"
            @select="chooseAction"
          />

          <section
            v-if="isSplitView && isPreparingAlternative"
            class="card shadow-sm case-action-execution-card"
          >
            <div class="card-body">
              <AlternativeBuilder
                :academic-context="academicContext"
                :case-item="item"
                @cancel="resetForm"
                @preview-change="updateAlternativePreview"
                @published="handleAlternativeUpdated"
                @schedule-range-change="updateAlternativeRange"
              />
            </div>
          </section>

          <details
            v-if="!(isSplitView && isPreparingAlternative)"
            class="card shadow-sm case-history"
          >
            <summary class="card-header fw-semibold">Historial ({{ events.length }})</summary>
            <div class="card-body">
              <ol class="case-timeline mb-0">
                <li v-for="event in events" :key="event.id">
                  <strong>{{ humanize(event.tipo) }}</strong>
                  <span v-if="event.estado_anterior" class="event-state">
                    {{ humanize(event.estado_anterior) }} → {{ humanize(event.estado_nuevo) }}
                  </span>
                  <p class="my-1 preserve-lines">{{ event.detalle }}</p>
                  <small class="text-body-secondary">
                    {{ event.autor.nombre }} · {{ new Date(event.creado_en).toLocaleString() }}
                    · {{ event.visibilidad === 'INTERNA' ? 'Interno' : 'Visible al estudiante' }}
                  </small>
                </li>
              </ol>
            </div>
          </details>
        </div>

        <div class="case-column-stack case-schedule-column">
          <AcademicScheduleCard
            v-if="academicContext"
            :academic-context="academicContext"
            :candidate-sections="alternativeRangeSections"
            :proposed-sections="previewSections"
          />
          <section v-else class="card shadow-sm">
            <div class="card-body">
              <h2 class="h5">Horario del estudiante</h2>
              <p class="text-body-secondary mb-0">
                No hay contexto académico disponible para este caso.
              </p>
            </div>
          </section>
        </div>

        <div
          v-if="isSplitView && isPreparingAlternative && !showAlternativeFocus"
          class="case-column-stack case-bottom-column"
        >
          <RequestedSectionCard
            :section="item.seccion_preferida"
            :sections="item.secciones_preferidas || []"
            is-coordinator
          />

          <details class="card shadow-sm case-history">
            <summary class="card-header fw-semibold">Historial ({{ events.length }})</summary>
            <div class="card-body">
              <ol class="case-timeline mb-0">
                <li v-for="event in events" :key="event.id">
                  <strong>{{ humanize(event.tipo) }}</strong>
                  <span v-if="event.estado_anterior" class="event-state">
                    {{ humanize(event.estado_anterior) }} → {{ humanize(event.estado_nuevo) }}
                  </span>
                  <p class="my-1 preserve-lines">{{ event.detalle }}</p>
                  <small class="text-body-secondary">
                    {{ event.autor.nombre }} · {{ new Date(event.creado_en).toLocaleString() }}
                    · {{ event.visibilidad === 'INTERNA' ? 'Interno' : 'Visible al estudiante' }}
                  </small>
                </li>
              </ol>
            </div>
          </details>
        </div>

        <aside
          v-if="showAlternativeFocus || !isSplitView || (hasActiveSideAction && !isPreparingAlternative)"
          class="case-column-stack case-actions-column"
        >
          <CaseActionsAccordion
            v-if="!isSplitView && !showAlternativeFocus"
            v-model:collapsed="actionsCollapsed"
            :actions="sideActions"
            :active-action="activeAction"
            :is-terminal="isTerminal"
            @select="chooseAction"
          />
          <section
            v-if="hasActiveSideAction"
            class="card shadow-sm case-action-execution-card"
          >
            <div class="card-body">
              <AlternativeBuilder
                v-if="activeAction === 'PROPONER_ALTERNATIVA'"
                :academic-context="academicContext"
                :case-item="item"
                @cancel="resetForm"
                @preview-change="updateAlternativePreview"
                @published="handleAlternativeUpdated"
                @schedule-range-change="updateAlternativeRange"
              />

              <CaseActionForm
                v-else
                v-model:detail="detail"
                v-model:result="result"
                v-model:result-source="resultSource"
                :action="activeAction"
                @cancel="resetForm"
                @submit="executeAction()"
              />
            </div>
          </section>
        </aside>
      </div>

      <div
        v-else
        class="case-workspace"
        :class="{ 'case-workspace-single': isTerminal || !sideActions.length }"
      >
        <main>
          <section class="card shadow-sm mb-3 request-explanation-card">
            <div class="card-body">
              <div class="d-flex flex-wrap align-items-center justify-content-between gap-2 mb-2">
                <h2 class="h5 mb-0">Solicitud</h2>
                <small class="text-body-secondary">
                  {{ new Date(item.creado_en).toLocaleString() }}
                </small>
              </div>
              <p class="preserve-lines mb-0">{{ item.explicacion }}</p>
            </div>
          </section>

          <RequestedSectionCard
            :section="item.seccion_preferida"
            :sections="item.secciones_preferidas || []"
          />

          <section v-if="item.resultado" class="card border-success shadow-sm mb-3">
            <div class="card-body">
              <h2 class="h5">Resultado</h2>
              <dl class="case-result-grid mb-3">
                <div>
                  <dt>Resultado registrado</dt>
                  <dd>{{ humanize(item.resultado) }}</dd>
                </div>
                <div>
                  <dt>Fuente</dt>
                  <dd>{{ humanize(item.fuente_resultado) }}</dd>
                </div>
              </dl>
              <p class="mb-0 preserve-lines">{{ item.detalle_resultado }}</p>
            </div>
          </section>
        </main>

        <aside v-if="!isTerminal && sideActions.length" class="case-actions-column">
          <section class="card shadow-sm mb-3">
            <div class="card-body">
              <h2 class="h5">Acciones</h2>
              <div class="d-flex flex-wrap gap-2">
                <button
                  v-for="action in sideActions"
                  :key="action"
                  type="button"
                  class="btn btn-outline-primary btn-sm"
                  @click="chooseAction(action)"
                >
                  {{ actionLabels[action] }}
                </button>
              </div>
            </div>
          </section>
        </aside>
      </div>

      <details v-if="!isCoordinator" class="card shadow-sm case-history">
        <summary class="card-header fw-semibold">Historial ({{ events.length }})</summary>
        <div class="card-body">
          <ol class="case-timeline mb-0">
            <li v-for="event in events" :key="event.id">
              <strong>{{ humanize(event.tipo) }}</strong>
              <span v-if="event.estado_anterior" class="event-state">
                {{ humanize(event.estado_anterior) }} → {{ humanize(event.estado_nuevo) }}
              </span>
              <p class="my-1 preserve-lines">{{ event.detalle }}</p>
              <small class="text-body-secondary">
                {{ event.autor.nombre }} · {{ new Date(event.creado_en).toLocaleString() }}
              </small>
            </li>
          </ol>
        </div>
      </details>

      <CaseAssignmentModal
        v-if="isCoordinator"
        :case-item="item"
        :open="assignmentOpen"
        @assigned="handleAssignment"
        @close="assignmentOpen = false"
      />

      <section v-if="!isTerminal && canCancel" class="cancel-request-section mt-4">
        <button
          v-if="activeAction !== 'CANCELAR'"
          type="button"
          class="btn btn-outline-danger btn-lg w-100"
          @click="chooseAction('CANCELAR')"
        >
          Cancelar solicitud
        </button>
        <div v-else class="card border-danger shadow-sm">
          <div class="card-body">
            <CaseActionForm
              v-model:detail="detail"
              v-model:result="result"
              v-model:result-source="resultSource"
              action="CANCELAR"
              @cancel="resetForm"
              @submit="executeAction()"
            />
          </div>
        </div>
      </section>
    </template>
  </section>
</template>
