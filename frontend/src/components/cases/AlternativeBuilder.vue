<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useCatalogStore } from '../../stores/catalog'
import { useRequestsStore } from '../../stores/requests'
import CourseSearchSelect from '../CourseSearchSelect.vue'
import SectionCapacitySummary from './SectionCapacitySummary.vue'
import SectionSchedule from './SectionSchedule.vue'

const props = defineProps({
  caseItem: {
    type: Object,
    required: true,
  },
  academicContext: {
    type: Object,
    default: null,
  },
})

const emit = defineEmits([
  'cancel',
  'preview-change',
  'published',
  'schedule-range-change',
])
const catalog = useCatalogStore()
const requests = useRequestsStore()

const type = ref('MISMO_CURSO')
const courseId = ref(props.caseItem.curso_id)
const sectionIds = ref([])
const explanation = ref('')
const requiresPriorManagement = ref(false)
const confirmedStaleData = ref(false)
const preview = ref(null)
const error = ref('')
const loadingCatalog = ref(false)
const previewing = ref(false)
const publishing = ref(false)
const onlyWithCapacity = ref(false)
const withoutScheduleConflict = ref(false)
const componentFilter = ref('')
const sectionSearchQuery = ref('')
const hoveredSection = ref(null)
const dayNames = {
  1: 'lunes',
  2: 'martes',
  3: 'miércoles',
  4: 'jueves',
  5: 'viernes',
  6: 'sábado',
  7: 'domingo',
}
const componentOrder = {
  TEORIA: 0,
  EJERCICIO: 1,
  LABORATORIO: 2,
}

const periodSections = computed(() => catalog.sections.filter(
  (section) => section.periodo_id === props.caseItem.periodo_id,
))
const courseIdsWithSections = computed(() => new Set(
  periodSections.value.map((section) => section.curso_id),
))
const courses = computed(() => catalog.courses
  .filter((course) => courseIdsWithSections.value.has(course.id))
  .filter((course) => (
    type.value === 'MISMO_CURSO'
      ? course.id === props.caseItem.curso_id
      : course.id !== props.caseItem.curso_id
  ))
  .sort((left, right) => left.codigo.localeCompare(right.codigo)))
const sections = computed(() => periodSections.value
  .filter((section) => section.curso_id === courseId.value)
  .sort((left, right) => (
    (componentOrder[left.componente] ?? 99)
      - (componentOrder[right.componente] ?? 99)
      || left.nrc.localeCompare(right.nrc)
  )))
const selectedCourse = computed(() => catalog.courses.find(
  (course) => course.id === courseId.value,
))
const componentOptions = computed(() => [...new Set(
  sections.value.map((section) => section.componente),
)])
const selectedSections = computed(() => sections.value.filter(
  (section) => sectionIds.value.includes(section.id),
))
const registeredScheduleBlocks = computed(() => (
  props.academicContext?.inscripciones || []
).flatMap((enrollment) => (enrollment.seccion.horarios || []).map((block) => ({
  ...block,
  courseCode: enrollment.seccion.curso.codigo,
  startMinutes: parseMinutes(block.hora_inicio),
  endMinutes: parseMinutes(block.hora_fin),
}))).filter((block) => block.startMinutes !== null && block.endMinutes !== null))
const filteredSections = computed(() => {
  const query = normalize(sectionSearchQuery.value)
  return sections.value.filter((section) => (
    (!onlyWithCapacity.value || section.cupos_disponibles > 0)
    && (!withoutScheduleConflict.value || !conflictCourseCodes(section).length)
    && (!componentFilter.value || section.componente === componentFilter.value)
    && (!query || sectionSearchText(section).includes(query))
  ))
})
const missingLinkCodes = computed(() => {
  const availableCodes = new Set(
    selectedSections.value.map((section) => section.liga_nrc).filter(Boolean),
  )
  return [...new Set(
    selectedSections.value
      .map((section) => section.liga_rel)
      .filter((code) => code && !availableCodes.has(code)),
  )]
})
const livePreviewSections = computed(() => {
  const candidates = [...selectedSections.value]
  if (
    hoveredSection.value
    && !candidates.some((section) => section.id === hoveredSection.value.id)
  ) {
    candidates.push(hoveredSection.value)
  }
  return candidates.map((section) => ({
    ...section,
    curso: selectedCourse.value,
  }))
})
const scheduleRangeSections = computed(() => sections.value.map((section) => ({
  ...section,
  curso: selectedCourse.value,
})))
const sectionsNeedingManagement = computed(() => selectedSections.value.filter(
  (section) => (
    section.cupos_disponibles != null
    && section.cupos_disponibles <= 0
    && section.capacidad_fisica != null
    && section.cupo_publicado != null
    && section.inscritos != null
    && section.capacidad_fisica > Math.max(section.cupo_publicado, section.inscritos)
  ),
))
const selectedNeedsManagement = computed(() => sectionsNeedingManagement.value.length > 0)
const canPreview = computed(() => (
  courseId.value
  && sectionIds.value.length
  && !missingLinkCodes.value.length
  && explanation.value.trim().length >= 10
  && !previewing.value
  && !publishing.value
))

onMounted(async () => {
  loadingCatalog.value = true
  error.value = ''
  try {
    await catalog.load()
  } catch (exception) {
    error.value = exception instanceof Error
      ? exception.message
      : 'No se pudo cargar el catálogo de secciones'
  } finally {
    loadingCatalog.value = false
  }
})

onBeforeUnmount(() => {
  emit('preview-change', [])
  emit('schedule-range-change', [])
})

watch(type, (value) => {
  courseId.value = value === 'MISMO_CURSO' ? props.caseItem.curso_id : undefined
  sectionIds.value = []
  componentFilter.value = ''
  sectionSearchQuery.value = ''
  hoveredSection.value = null
  preview.value = null
})

watch(courseId, () => {
  sectionIds.value = []
  componentFilter.value = ''
  sectionSearchQuery.value = ''
  hoveredSection.value = null
  preview.value = null
})

watch([onlyWithCapacity, withoutScheduleConflict, componentFilter, sectionSearchQuery], () => {
  hoveredSection.value = null
})

watch(
  livePreviewSections,
  (sectionsToPreview) => emit('preview-change', sectionsToPreview),
  { immediate: true },
)

watch(
  scheduleRangeSections,
  (sectionsInRange) => emit('schedule-range-change', sectionsInRange),
  { immediate: true },
)

watch(selectedNeedsManagement, (needsManagement) => {
  if (needsManagement) requiresPriorManagement.value = true
})

watch(
  [sectionIds, explanation, requiresPriorManagement],
  () => {
    preview.value = null
    error.value = ''
  },
  { deep: true },
)

function payload() {
  return {
    version: props.caseItem.version,
    tipo: type.value,
    seccion_ids: [...sectionIds.value],
    explicacion: explanation.value.trim(),
    requiere_gestion_previa: requiresPriorManagement.value,
    confirmo_datos_obsoletos: confirmedStaleData.value,
  }
}

function parseMinutes(value) {
  if (!value) return null
  const [hour, minute] = String(value).split(':').map(Number)
  if (!Number.isFinite(hour) || !Number.isFinite(minute)) return null
  return hour * 60 + minute
}

function normalize(value) {
  return String(value || '')
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLocaleLowerCase('es')
}

function formatComponent(value) {
  const labels = {
    TEORIA: 'Teoría',
    EJERCICIO: 'Ejercicio',
    LABORATORIO: 'Laboratorio',
  }
  return labels[value] || String(value || '')
    .replaceAll('_', ' ')
    .toLocaleLowerCase('es')
    .replace(/^./, (character) => character.toLocaleUpperCase('es'))
}

function scheduleSummary(section) {
  if (!section.horarios?.length) return 'Horario no disponible'
  return section.horarios.map((block) => (
    `${dayNames[Number(block.dia_semana)] || `día ${block.dia_semana}`}`
      + ` · ${String(block.hora_inicio || '').slice(0, 5)}`
      + `–${String(block.hora_fin || '').slice(0, 5)}`
  )).join('; ')
}

function sectionSearchText(section) {
  return normalize([
    selectedCourse.value?.codigo,
    selectedCourse.value?.nombre,
    section.nrc,
    section.componente,
    formatComponent(section.componente),
    section.liga_nrc,
    section.liga_rel,
    scheduleSummary(section),
  ].filter(Boolean).join(' '))
}

function removeSection(sectionId) {
  sectionIds.value = sectionIds.value.filter((id) => id !== sectionId)
}

function clearSections() {
  sectionIds.value = []
}

function conflictCourseCodes(section) {
  const conflicts = new Set()
  for (const candidate of section.horarios || []) {
    const startMinutes = parseMinutes(candidate.hora_inicio)
    const endMinutes = parseMinutes(candidate.hora_fin)
    if (startMinutes === null || endMinutes === null) continue
    for (const registered of registeredScheduleBlocks.value) {
      if (
        Number(candidate.dia_semana) === Number(registered.dia_semana)
        && startMinutes < registered.endMinutes
        && endMinutes > registered.startMinutes
      ) {
        conflicts.add(registered.courseCode)
      }
    }
  }
  return [...conflicts]
}

async function runPreview() {
  if (!canPreview.value) return
  error.value = ''
  previewing.value = true
  try {
    preview.value = await requests.previewAlternative(props.caseItem.id, payload())
    confirmedStaleData.value = false
  } catch (exception) {
    error.value = exception instanceof Error
      ? exception.message
      : 'No se pudo revisar la alternativa'
  } finally {
    previewing.value = false
  }
}

async function publish() {
  if (
    !preview.value?.valida
    || (preview.value.requiere_confirmacion_datos && !confirmedStaleData.value)
  ) return
  error.value = ''
  publishing.value = true
  try {
    const alternative = await requests.publishAlternative(
      props.caseItem.id,
      payload(),
    )
    emit('published', alternative)
  } catch (exception) {
    error.value = exception instanceof Error
      ? exception.message
      : 'No se pudo publicar la alternativa'
  } finally {
    publishing.value = false
  }
}
</script>

<template>
  <form class="alternative-builder" @submit.prevent="runPreview">
    <header class="alternative-builder-header d-flex flex-wrap justify-content-between gap-2">
      <div>
        <h3 class="h5 mb-1">Preparar alternativa</h3>
        <p class="small text-body-secondary mb-0">
          Primero revisa las ligaduras, el periodo y las advertencias; luego publícala.
        </p>
      </div>
      <button type="button" class="btn btn-outline-secondary btn-sm" @click="emit('cancel')">
        Volver
      </button>
    </header>

    <div
      class="alternative-builder-scroll"
      tabindex="0"
      aria-label="Configuración y selección de secciones para la alternativa"
    >
      <div v-if="error" class="alert alert-danger" role="alert">{{ error }}</div>
      <div v-if="loadingCatalog" class="d-flex align-items-center gap-2 py-3" role="status">
        <span class="spinner-border spinner-border-sm" aria-hidden="true" />
        Cargando secciones…
      </div>

      <template v-else>
      <div class="alternative-form-grid mb-3">
        <label class="form-label mb-0">
          Tipo
          <select v-model="type" class="form-select mt-1">
            <option value="MISMO_CURSO">Otra combinación del curso solicitado</option>
            <option value="OTRO_CURSO">Otra materia</option>
          </select>
        </label>

        <label class="form-label mb-0">
          Curso de la alternativa
          <CourseSearchSelect
            class="mt-1"
            :courses="courses"
            input-id="alternative-course"
            :model-value="courseId"
            placeholder="Escribe un código o nombre"
            @update:model-value="courseId = $event"
          />
        </label>
      </div>

      <div class="alternative-quick-filters mb-3" aria-label="Filtros de secciones">
        <label class="alternative-section-search mb-0">
          <span class="visually-hidden">Buscar una sección alternativa</span>
          <i class="fa-solid fa-magnifying-glass" aria-hidden="true"></i>
          <input
            v-model="sectionSearchQuery"
            type="search"
            class="form-control form-control-sm"
            placeholder="Buscar NRC, curso o día"
          />
        </label>
        <div class="alternative-filter-toggles">
          <label class="alternative-filter-toggle mb-0">
            <input v-model="onlyWithCapacity" class="form-check-input" type="checkbox" />
            <span>Solo con cupos</span>
          </label>
          <label class="alternative-filter-toggle mb-0">
            <input v-model="withoutScheduleConflict" class="form-check-input" type="checkbox" />
            <span>Sin cruce horario</span>
          </label>
        </div>
        <label v-if="componentOptions.length > 1" class="alternative-component-filter mb-0">
          <span>Componente</span>
          <select v-model="componentFilter" class="form-select form-select-sm">
            <option value="">Todos los componentes</option>
            <option v-for="component in componentOptions" :key="component" :value="component">
              {{ formatComponent(component) }}
            </option>
          </select>
        </label>
      </div>

      <section class="alternative-selection-summary mb-3" aria-live="polite">
        <div class="alternative-selection-heading">
          <strong>Seleccionadas ({{ selectedSections.length }})</strong>
          <button
            v-if="selectedSections.length"
            type="button"
            class="btn btn-link btn-sm p-0"
            @click="clearSections"
          >
            Limpiar selección
          </button>
        </div>
        <div v-if="selectedSections.length" class="alternative-selected-chips mt-2">
          <span
            v-for="section in selectedSections"
            :key="section.id"
            class="alternative-selected-chip"
          >
            <span>
              NRC {{ section.nrc }} · {{ formatComponent(section.componente) }}
              <small>{{ scheduleSummary(section) }}</small>
            </span>
            <button
              type="button"
              :aria-label="`Quitar NRC ${section.nrc}`"
              @click="removeSection(section.id)"
            >
              <i class="fa-solid fa-xmark" aria-hidden="true"></i>
            </button>
          </span>
        </div>
        <p v-else class="small text-body-secondary mb-0 mt-1">
          Elige las secciones y revísalas aquí antes de validar.
        </p>
      </section>

      <fieldset class="mb-3">
        <legend class="h6">Secciones que forman la alternativa</legend>
        <p
          v-if="sections.some((section) => section.liga_nrc || section.liga_rel)"
          class="small text-body-secondary"
        >
          Selecciona todos los componentes exigidos. “Requiere” debe coincidir con
          el código “Liga” de otra sección incluida.
        </p>
        <div v-if="filteredSections.length" class="alternative-section-list">
          <label
            v-for="section in filteredSections"
            :key="section.id"
            class="alternative-section-option border rounded p-2"
            @mouseenter="hoveredSection = section"
            @mouseleave="hoveredSection = null"
          >
            <input v-model="sectionIds" type="checkbox" :value="section.id" class="form-check-input" />
            <span class="min-w-0 flex-grow-1">
              <strong>
                NRC {{ section.nrc }}
                <template v-if="componentOptions.length > 1">
                  · {{ formatComponent(section.componente) }}
                </template>
              </strong>
              <span
                v-if="section.liga_nrc || section.liga_rel"
                class="d-block small text-body-secondary"
              >
                <template v-if="section.liga_nrc">Liga {{ section.liga_nrc }}</template>
                <template v-if="section.liga_rel"> · requiere {{ section.liga_rel }}</template>
              </span>
              <SectionSchedule :schedules="section.horarios || []" class="mt-2" />
              <span
                v-if="conflictCourseCodes(section).length"
                class="schedule-conflict-text d-block small mt-1"
              >
                Cruce: {{ conflictCourseCodes(section).join(', ') }}
              </span>
              <SectionCapacitySummary
                :section="section"
                :show-assessment="false"
                class="mt-2"
              />
            </span>
          </label>
        </div>
        <p v-else-if="sections.length" class="border rounded p-3 small text-body-secondary mb-0">
          Ninguna sección coincide con la búsqueda o los filtros seleccionados.
        </p>
        <p v-else class="alert alert-warning mb-0">
          No hay secciones disponibles para este curso y periodo.
        </p>
        <p v-if="missingLinkCodes.length" class="linkage-warning small mb-0 mt-2" role="status">
          Completa la ligadura requerida: {{ missingLinkCodes.join(', ') }}.
        </p>
      </fieldset>

      <section v-if="preview" class="alternative-preview" aria-live="polite">
        <div
          class="alert"
          :class="preview.valida ? 'alert-success' : 'alert-danger'"
          role="status"
        >
          <strong>{{ preview.valida ? 'La combinación es publicable' : 'Hay errores bloqueantes' }}</strong>
          <ul v-if="preview.errores.length" class="mb-0 mt-2">
            <li v-for="item in preview.errores" :key="item">{{ item }}</li>
          </ul>
        </div>
        <div v-if="preview.advertencias.length" class="alert alert-warning">
          <strong>Advertencias no bloqueantes</strong>
          <ul class="mb-0 mt-2">
            <li v-for="item in preview.advertencias" :key="item">{{ item }}</li>
          </ul>
        </div>
        <div v-if="preview.secciones.length" class="border rounded p-3 mb-3">
          <strong class="d-block mb-2">Combinación revisada</strong>
          <div
            v-for="(section, index) in preview.secciones"
            :key="section.id"
            :class="{ 'border-top pt-2 mt-2': index > 0 }"
          >
            <span class="small fw-semibold">
              {{ section.curso.codigo }} · NRC {{ section.nrc }} ·
              {{ section.componente.replaceAll('_', ' ') }}
            </span>
            <SectionSchedule :schedules="section.horarios || []" class="mt-1" />
            <SectionCapacitySummary :section="section" class="mt-2" />
          </div>
        </div>
        <label
          v-if="preview.requiere_confirmacion_datos"
          class="form-check border border-warning rounded p-3 mb-3 alternative-stale-confirmation"
        >
          <input v-model="confirmedStaleData" class="form-check-input" type="checkbox" />
          <span class="form-check-label ms-1">
            <strong class="d-block">
              Confirmo que revisé el horario mostrado y su fecha de actualización
            </strong>
            <small class="text-body-secondary">
              Esta confirmación quedará registrada con tu usuario y la fecha de publicación.
            </small>
          </span>
        </label>
        <p class="small text-body-secondary mb-0">
          Contexto: {{ preview.cobertura_contexto || 'SIN_DATOS' }} ·
          {{ preview.fuente_contexto || 'sin fuente' }} ·
          {{ preview.corte_contexto_en
            ? new Date(preview.corte_contexto_en).toLocaleString('es-EC')
            : 'sin fecha de corte' }}
        </p>
      </section>

      <p v-if="selectedSections.length" class="visually-hidden" aria-live="polite">
        {{ selectedSections.length }} secciones seleccionadas.
      </p>
      </template>
    </div>

    <footer v-if="!loadingCatalog" class="alternative-builder-footer">
      <label class="form-label d-block mb-3">
        Explicación visible para el estudiante
        <textarea
          v-model="explanation"
          class="form-control mt-1"
          minlength="10"
          maxlength="3000"
          required
        />
      </label>

      <label class="form-check border rounded p-3 mb-3 alternative-management-check">
        <input
          v-model="requiresPriorManagement"
          class="form-check-input"
          type="checkbox"
          :disabled="selectedNeedsManagement"
        />
        <span class="form-check-label ms-1">
          <strong class="d-block">
            Coordinación debe realizar una gestión antes del intento de inscripción
          </strong>
          <small class="text-body-secondary">
            Márcala si el estudiante no podrá intentar inscribirse inmediatamente después de aceptar.
          </small>
        </span>
      </label>

      <div class="d-flex flex-wrap gap-2">
        <button type="submit" class="btn btn-primary" :disabled="!canPreview">
          {{ previewing ? 'Revisando…' : 'Revisar alternativa' }}
        </button>
        <button
          type="button"
          class="btn btn-danger"
          :disabled="!preview?.valida
            || (preview?.requiere_confirmacion_datos && !confirmedStaleData)
            || publishing"
          @click="publish"
        >
          {{ publishing ? 'Publicando…' : 'Publicar al estudiante' }}
        </button>
      </div>
    </footer>
  </form>
</template>
