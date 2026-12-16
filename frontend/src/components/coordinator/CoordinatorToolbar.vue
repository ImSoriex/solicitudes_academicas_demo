<script setup>
import { stateFilters } from '../../caseLabels'
import CourseSearchSelect from '../CourseSearchSelect.vue'

const props = defineProps({
  courses: {
    type: Array,
    required: true,
  },
  courseId: {
    type: Number,
    default: undefined,
  },
  estado: {
    type: String,
    default: '',
  },
  search: {
    type: String,
    default: '',
  },
  view: {
    type: String,
    required: true,
  },
  assignmentScope: {
    type: String,
    required: true,
  },
  onlyNovelty: {
    type: Boolean,
    default: false,
  },
  order: {
    type: String,
    default: 'ACTUALIZACION',
  },
})

const emit = defineEmits([
  'update:courseId',
  'update:estado',
  'update:search',
  'update:view',
  'update:assignmentScope',
  'update:onlyNovelty',
  'update:order',
])

</script>

<template>
  <section class="card shadow-sm coordinator-toolbar" aria-label="Filtros de bandeja">
    <div class="card-body d-grid gap-3">
      <div class="row g-3 align-items-end">
        <div class="col-12 col-lg-4">
          <label for="coordinator-search" class="form-label">Buscar</label>
          <input
            id="coordinator-search"
            :value="search"
            type="search"
            class="form-control"
            placeholder="Estudiante, correo, NRC, código o solicitud"
            @input="emit('update:search', $event.target.value)"
          />
        </div>

        <div class="col-12 col-lg-3">
          <label for="coordinator-course" class="form-label">Materia</label>
          <CourseSearchSelect
            input-id="coordinator-course"
            :courses="courses"
            :model-value="courseId"
            placeholder="Escribe un código o nombre"
            @update:model-value="emit('update:courseId', $event)"
          />
        </div>

        <div class="col-12 col-lg-3">
          <label for="coordinator-assignment" class="form-label">Asignación</label>
          <select
            id="coordinator-assignment"
            :value="assignmentScope"
            class="form-select"
            @change="emit('update:assignmentScope', $event.target.value)"
          >
            <option value="MIOS">Mis casos</option>
            <option value="SIN_ASIGNAR">Sin asignar</option>
            <option value="TODOS">Todos</option>
          </select>
        </div>

        <div class="col-12 col-lg-2">
          <span class="form-label d-block">Vista</span>
          <div
            class="btn-group coordinator-view-switch"
            role="group"
            aria-label="Modo de bandeja"
          >
            <button
              type="button"
              class="btn"
              :class="view === 'table' ? 'btn-primary' : 'btn-outline-primary'"
              :aria-pressed="view === 'table'"
              aria-label="Vista de tabla"
              title="Vista de tabla"
              @click="emit('update:view', 'table')"
            >
              <svg aria-hidden="true" viewBox="0 0 24 24" focusable="false">
                <path d="M3 5h18v14H3zM3 10h18M3 14.5h18M8 5v14" />
              </svg>
              <span class="visually-hidden">Vista de tabla</span>
            </button>
            <button
              type="button"
              class="btn"
              :class="view === 'split' ? 'btn-primary' : 'btn-outline-primary'"
              :aria-pressed="view === 'split'"
              aria-label="Vista de detalles"
              title="Vista de detalles"
              @click="emit('update:view', 'split')"
            >
              <svg aria-hidden="true" viewBox="0 0 24 24" focusable="false">
                <path d="M3 5h18v14H3zM9 5v14M12 9h6M12 13h6M12 16h4" />
              </svg>
              <span class="visually-hidden">Vista de detalles</span>
            </button>
          </div>
        </div>
      </div>

      <div class="coordinator-state-filters" aria-label="Filtrar por estado">
        <button
          v-for="filter in stateFilters"
          :key="filter[0] || 'all'"
          type="button"
          class="btn btn-sm flex-shrink-0"
          :class="estado === filter[0] ? 'btn-dark' : 'btn-outline-secondary'"
          :aria-pressed="estado === filter[0]"
          @click="emit('update:estado', filter[0])"
        >
          {{ filter[1] }}
        </button>
      </div>

      <div class="d-flex flex-wrap align-items-center gap-3">
        <div class="form-check form-switch mb-0">
          <input
            id="coordinator-only-novelty"
            :checked="onlyNovelty"
            class="form-check-input"
            type="checkbox"
            role="switch"
            @change="emit('update:onlyNovelty', $event.target.checked)"
          />
          <label class="form-check-label" for="coordinator-only-novelty">
            Solo casos con novedades
          </label>
        </div>
        <div class="d-flex align-items-center gap-2 ms-lg-auto">
          <label class="form-label mb-0 text-nowrap" for="coordinator-order">
            Ordenar por
          </label>
          <select
            id="coordinator-order"
            :value="order"
            class="form-select form-select-sm"
            @change="emit('update:order', $event.target.value)"
          >
            <option value="ACTUALIZACION">Actualización del caso</option>
            <option value="NOVEDAD_RECIENTE">Novedad más reciente</option>
          </select>
        </div>
      </div>
    </div>
  </section>
</template>
