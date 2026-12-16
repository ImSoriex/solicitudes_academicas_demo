<script setup>
import { computed, ref, watch } from 'vue'
import CourseSearchSelect from './CourseSearchSelect.vue'
import SectionSchedule from './cases/SectionSchedule.vue'

const model = defineModel({
  type: Object,
  required: true,
})

const props = defineProps({
  canRemove: { type: Boolean, default: false },
  courses: { type: Array, required: true },
  errors: { type: Object, default: () => ({}) },
  index: { type: Number, required: true },
  periodId: { type: Number, default: undefined },
  sections: { type: Array, required: true },
  selectedCourseIds: { type: Array, required: true },
})

const emit = defineEmits(['field-change', 'remove'])
const componentFilter = ref('')
const searchQuery = ref('')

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

const courseId = computed({
  get: () => model.value.courseId,
  set: (value) => {
    model.value = { ...model.value, courseId: value, sectionIds: [] }
    emit('field-change', 'courseId')
    emit('field-change', 'sectionIds')
  },
})

const sectionIds = computed({
  get: () => model.value.sectionIds || [],
  set: (value) => {
    model.value = { ...model.value, sectionIds: value }
    emit('field-change', 'sectionIds')
  },
})

const explanation = computed({
  get: () => model.value.explanation,
  set: (value) => {
    model.value = { ...model.value, explanation: value }
    emit('field-change', 'explanation')
  },
})

const collapsed = computed({
  get: () => Boolean(model.value.collapsed),
  set: (value) => {
    model.value = { ...model.value, collapsed: value }
  },
})

const selectedCourse = computed(() => props.courses.find(
  (course) => course.id === courseId.value,
))
const excludedCourseIds = computed(() => props.selectedCourseIds.filter(
  (selectedId) => selectedId !== courseId.value,
))

const availableSections = computed(() => props.sections
  .filter((section) => (
    section.periodo_id === props.periodId
    && section.curso_id === courseId.value
  ))
  .sort((left, right) => (
    (componentOrder[left.componente] ?? 99)
      - (componentOrder[right.componente] ?? 99)
    || String(left.nrc).localeCompare(String(right.nrc))
  )))

const componentOptions = computed(() => [...new Set(
  availableSections.value.map((section) => section.componente),
)].map((component) => ({
  value: component,
  label: formatComponent(component),
  count: availableSections.value.filter((section) => section.componente === component).length,
})))

const selectedSections = computed(() => availableSections.value.filter(
  (section) => sectionIds.value.includes(section.id),
))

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

const hasRepeatedComponent = computed(() => {
  const components = selectedSections.value.map(
    (section) => String(section.componente).trim().toUpperCase(),
  )
  return new Set(components).size !== components.length
})

const isComplete = computed(() => (
  courseId.value !== undefined
  && sectionIds.value.length > 0
  && explanation.value.trim().length >= 10
  && !missingLinkCodes.value.length
  && !hasRepeatedComponent.value
))

const filteredSections = computed(() => {
  const query = normalize(searchQuery.value)
  return availableSections.value.filter((section) => (
    (!componentFilter.value || section.componente === componentFilter.value)
    && (!query || sectionSearchText(section).includes(query))
  ))
})

watch(
  () => props.periodId,
  () => {
    model.value = {
      ...model.value,
      courseId: undefined,
      sectionIds: [],
      collapsed: false,
    }
    componentFilter.value = ''
    searchQuery.value = ''
    emit('field-change', 'courseId')
    emit('field-change', 'sectionIds')
  },
)

watch(courseId, () => {
  componentFilter.value = ''
  searchQuery.value = ''
})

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

function formatTime(value) {
  return value ? String(value).slice(0, 5) : '—'
}

function scheduleSummary(section) {
  if (!section.horarios?.length) return 'Horario no disponible'
  return section.horarios.map((block) => (
    `${dayNames[Number(block.dia_semana)] || `día ${block.dia_semana}`}`
      + ` · ${formatTime(block.hora_inicio)}–${formatTime(block.hora_fin)}`
  )).join('; ')
}

function sectionSearchText(section) {
  return normalize([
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

function capacityLabel(section) {
  if (section.cupos_disponibles == null) return 'Cupos: —'
  const capacity = section.cupo_publicado ?? section.capacidad_fisica
  return capacity == null
    ? `Cupos: ${section.cupos_disponibles}`
    : `Cupos: ${section.cupos_disponibles}/${capacity}`
}
</script>

<template>
  <article
    class="card shadow-sm request-course-card"
    :class="{ 'is-collapsed': collapsed }"
  >
    <div class="card-body">
      <header class="request-card-header">
        <div class="min-w-0">
          <div class="d-flex flex-wrap align-items-center gap-2">
            <span class="eyebrow">Solicitud {{ index + 1 }}</span>
            <span
              class="request-completion-badge"
              :class="isComplete ? 'is-complete' : 'is-incomplete'"
            >
              {{ isComplete ? 'Completa' : 'Incompleta' }}
            </span>
          </div>
          <h2 v-if="!collapsed" class="h4 mt-1 mb-0">Curso y sección</h2>
        </div>

        <div class="request-card-actions">
          <button
            type="button"
            class="btn btn-outline-secondary btn-sm"
            :aria-expanded="!collapsed"
            @click="collapsed = !collapsed"
          >
            {{ collapsed ? 'Editar' : 'Colapsar' }}
          </button>
          <button
            v-if="canRemove"
            type="button"
            class="btn btn-outline-danger btn-sm"
            @click="emit('remove')"
          >
            Quitar
          </button>
        </div>
      </header>

      <div v-if="collapsed" class="request-collapsed-summary">
        <h3 class="h5 mb-2">
          <template v-if="selectedCourse">
            {{ selectedCourse.codigo }} — {{ selectedCourse.nombre }}
          </template>
          <template v-else>Curso pendiente</template>
        </h3>
        <div v-if="selectedSections.length" class="request-selected-chips mb-2">
          <span
            v-for="section in selectedSections"
            :key="section.id"
            class="request-summary-chip"
          >
            {{ section.nrc }} · {{ formatComponent(section.componente) }} ·
            {{ scheduleSummary(section) }}
          </span>
        </div>
        <p v-else class="text-body-secondary mb-2">Aún no hay secciones seleccionadas.</p>
        <p class="mb-0 preserve-lines">
          <strong>Explicación:</strong>
          {{ explanation.trim() || 'Pendiente.' }}
        </p>
      </div>

      <template v-else>
        <div class="new-request-workspace">
          <section class="request-course-column" :aria-labelledby="`request-course-heading-${model.id}`">
            <h3 :id="`request-course-heading-${model.id}`" class="visually-hidden">
              Curso seleccionado
            </h3>
            <label class="form-label mb-0" :for="`request-course-${model.id}`">
              Curso <span class="required-indicator" aria-hidden="true">*</span>
              <span class="visually-hidden">(obligatorio)</span>
              <CourseSearchSelect
                class="mt-1"
                :courses="courses"
                :disabled="!periodId || courses.length === 0"
                :excluded-course-ids="excludedCourseIds"
                :input-id="`request-course-${model.id}`"
                :invalid="Boolean(errors.courseId)"
                :model-value="courseId"
                :placeholder="!periodId
                  ? 'Selecciona primero un periodo'
                  : courses.length === 0
                    ? 'No hay cursos para este periodo'
                    : 'Escribe un código o nombre'"
                @update:model-value="courseId = $event"
              />
              <span
                v-if="errors.courseId"
                :id="`request-course-error-${model.id}`"
                class="invalid-feedback d-block"
              >
                {{ errors.courseId }}
              </span>
            </label>

            <div class="request-selected-panel">
              <div class="request-selected-heading">
                <strong>Seleccionadas ({{ selectedSections.length }} · mín. 1):</strong>
                <button
                  v-if="selectedSections.length"
                  type="button"
                  class="btn btn-link btn-sm p-0"
                  @click="clearSections"
                >
                  Limpiar selección
                </button>
              </div>
              <div v-if="selectedSections.length" class="request-selected-chips">
                <span
                  v-for="section in selectedSections"
                  :key="section.id"
                  class="request-selected-chip"
                >
                  {{ section.nrc }} · {{ formatComponent(section.componente) }}
                  <button
                    type="button"
                    :aria-label="`Quitar NRC ${section.nrc}`"
                    @click="removeSection(section.id)"
                  >
                    <i class="fa-solid fa-xmark" aria-hidden="true"></i>
                  </button>
                </span>
              </div>
              <p v-else class="small text-body-secondary mb-0">
                Las secciones que elijas aparecerán aquí.
              </p>
            </div>
          </section>

          <fieldset class="request-section-fieldset" :disabled="!periodId || !courseId">
            <legend class="h4 mb-1">
              Secciones preferidas <span class="required-indicator" aria-hidden="true">*</span>
            </legend>
            <p class="text-body-secondary mb-3">
              Selecciona al menos una sección. Si una sección tiene ligadura,
              selecciona también todos sus componentes requeridos.
            </p>

            <div v-if="courseId && availableSections.length" class="request-section-tools">
              <div class="request-component-filters" aria-label="Filtrar por componente">
                <button
                  type="button"
                  class="request-component-filter"
                  :class="{ active: !componentFilter }"
                  @click="componentFilter = ''"
                >
                  Todos ({{ availableSections.length }})
                </button>
                <button
                  v-for="component in componentOptions"
                  :key="component.value"
                  type="button"
                  class="request-component-filter"
                  :class="{ active: componentFilter === component.value }"
                  @click="componentFilter = component.value"
                >
                  {{ component.label }} ({{ component.count }})
                </button>
              </div>

              <label class="request-section-search">
                <span class="visually-hidden">Buscar una sección</span>
                <i class="fa-solid fa-magnifying-glass" aria-hidden="true"></i>
                <input
                  v-model="searchQuery"
                  type="search"
                  class="form-control form-control-sm"
                  placeholder="Buscar NRC, código u horario"
                />
              </label>
            </div>

            <div
              v-if="availableSections.length"
              class="request-section-options"
              :class="{ 'is-invalid': errors.sectionIds }"
            >
              <label
                v-for="section in filteredSections"
                :key="section.id"
                class="request-section-option"
              >
                <input
                  v-model="sectionIds"
                  class="form-check-input"
                  type="checkbox"
                  :value="section.id"
                />
                <span class="request-section-copy">
                  <span class="request-section-title">
                    <span>NRC {{ section.nrc }} · {{ formatComponent(section.componente) }}</span>
                    <small>{{ capacityLabel(section) }}</small>
                  </span>
                  <small
                    v-if="section.liga_nrc || section.liga_rel"
                    class="d-block text-body-secondary"
                  >
                    Código {{ section.liga_nrc || '—' }}
                    <template v-if="section.liga_rel"> · requiere {{ section.liga_rel }}</template>
                  </small>
                  <SectionSchedule :schedules="section.horarios || []" class="mt-1" />
                </span>
              </label>
              <p v-if="!filteredSections.length" class="request-section-empty mb-0">
                Ninguna sección coincide con la búsqueda o el filtro seleccionado.
              </p>
            </div>
            <p v-else class="small text-body-secondary mb-0">
              {{ courseId ? 'No hay secciones disponibles.' : 'Selecciona primero un curso.' }}
            </p>
            <p v-if="missingLinkCodes.length" class="request-linkage-warning mb-0" role="status">
              Ligadura pendiente: selecciona también una sección con código
              <strong>{{ missingLinkCodes.join(', ') }}</strong>.
            </p>
            <span v-if="errors.sectionIds" class="invalid-feedback d-block">
              {{ errors.sectionIds }}
            </span>
          </fieldset>
        </div>

        <label class="form-label d-block request-explanation-field" :for="`request-explanation-${model.id}`">
          Explicación <span class="required-indicator" aria-hidden="true">*</span>
          <span class="visually-hidden">(obligatorio)</span>
          <textarea
            :id="`request-explanation-${model.id}`"
            v-model="explanation"
            class="form-control mt-2"
            :class="{ 'is-invalid': errors.explanation }"
            :aria-describedby="errors.explanation ? `request-explanation-error-${model.id}` : undefined"
            :aria-invalid="Boolean(errors.explanation)"
            minlength="10"
            maxlength="3000"
            placeholder="Explica el impedimento para este curso."
            required
          />
        </label>
        <div
          v-if="errors.explanation"
          :id="`request-explanation-error-${model.id}`"
          class="invalid-feedback d-block"
        >
          {{ errors.explanation }}
        </div>
      </template>
    </div>
  </article>
</template>
