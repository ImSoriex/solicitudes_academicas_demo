<script setup>
import { computed } from 'vue'

const props = defineProps({
  academicContext: {
    type: Object,
    required: true,
  },
  candidateSections: {
    type: Array,
    default: () => [],
  },
  proposedSections: {
    type: Array,
    default: () => [],
  },
})

const dayLabels = {
  1: 'Lunes',
  2: 'Martes',
  3: 'Miércoles',
  4: 'Jueves',
  5: 'Viernes',
  6: 'Sábado',
  7: 'Domingo',
}

const coverageLabels = {
  SIN_DATOS: 'Datos no disponibles',
  INCOMPLETA: 'Datos parciales',
  COMPLETA: 'Registro importado: completo',
}

const minuteHeight = 0.82

function parseMinutes(value) {
  if (!value) return null
  const [hour, minute] = value.split(':').map(Number)
  if (!Number.isFinite(hour) || !Number.isFinite(minute)) return null
  return hour * 60 + minute
}

function formatTime(value) {
  return value?.slice(0, 5) || 'Hora desconocida'
}

function formatDateTime(value) {
  return value ? new Date(value).toLocaleString('es-EC') : 'Sin fecha de actualización'
}

const registeredScheduleEvents = computed(() => (props.academicContext.inscripciones || []).flatMap(
  (enrollment, enrollmentIndex) => (enrollment.seccion.horarios || []).map((block) => ({
    ...block,
    kind: 'registered',
    enrollment,
    enrollmentIndex,
    startMinutes: parseMinutes(block.hora_inicio),
    endMinutes: parseMinutes(block.hora_fin),
  })).filter((block) => (
    block.startMinutes !== null && block.endMinutes !== null
  )),
))

const proposedScheduleEvents = computed(() => props.proposedSections.flatMap(
  (section, sectionIndex) => (section.horarios || []).map((block, blockIndex) => ({
    ...block,
    id: block.id || `${section.id}-${blockIndex}`,
    kind: 'proposed',
    section,
    sectionIndex,
    startMinutes: parseMinutes(block.hora_inicio),
    endMinutes: parseMinutes(block.hora_fin),
  })).filter((block) => (
    block.startMinutes !== null && block.endMinutes !== null
  )).map((block) => ({
    ...block,
    conflicts: conflictCourseCodes(block),
  })),
))

const candidateScheduleEvents = computed(() => props.candidateSections.flatMap(
  (section) => (section.horarios || []).map((block) => ({
    ...block,
    startMinutes: parseMinutes(block.hora_inicio),
    endMinutes: parseMinutes(block.hora_fin),
  })).filter((block) => (
    block.startMinutes !== null && block.endMinutes !== null
  )),
))

const scheduleEvents = computed(() => [
  ...registeredScheduleEvents.value,
  ...proposedScheduleEvents.value,
])

const rangeEvents = computed(() => [
  ...registeredScheduleEvents.value,
  ...candidateScheduleEvents.value,
])

const visibleDays = computed(() => {
  const days = new Set(rangeEvents.value.map((block) => Number(block.dia_semana)))
  const base = [1, 2, 3, 4, 5]
  if (days.has(6)) base.push(6)
  if (days.has(7)) base.push(7)
  return base
})

const startMinutes = computed(() => {
  if (!rangeEvents.value.length) return 8 * 60
  const firstEvent = Math.floor(
    Math.min(...rangeEvents.value.map((block) => block.startMinutes)) / 60,
  ) * 60
  return Math.min(8 * 60, firstEvent)
})

const endMinutes = computed(() => {
  if (!rangeEvents.value.length) return 18 * 60
  const lastEvent = Math.ceil(
    Math.max(...rangeEvents.value.map((block) => block.endMinutes)) / 60,
  ) * 60
  return Math.max(18 * 60, lastEvent)
})

const gridHeight = computed(() => Math.max(
  2 * 60 * minuteHeight,
  (endMinutes.value - startMinutes.value) * minuteHeight,
))

const timeMarks = computed(() => {
  const marks = []
  for (let minute = startMinutes.value; minute <= endMinutes.value; minute += 60) {
    marks.push({
      minute,
      label: `${String(Math.floor(minute / 60)).padStart(2, '0')}:00`,
    })
  }
  return marks
})

function blocksForDay(day) {
  return scheduleEvents.value.filter((block) => Number(block.dia_semana) === Number(day))
}

function conflictCourseCodes(candidate) {
  return [...new Set(registeredScheduleEvents.value
    .filter((registered) => (
      Number(candidate.dia_semana) === Number(registered.dia_semana)
      && candidate.startMinutes < registered.endMinutes
      && candidate.endMinutes > registered.startMinutes
    ))
    .map((registered) => registered.enrollment.seccion.curso.codigo))]
}

function blockStyle(block) {
  return {
    top: `${(block.startMinutes - startMinutes.value) * minuteHeight}px`,
    height: `${Math.max((block.endMinutes - block.startMinutes) * minuteHeight, 38)}px`,
  }
}

function markStyle(mark) {
  if (mark.minute === startMinutes.value) {
    return { top: '0.35rem', transform: 'none' }
  }
  if (mark.minute === endMinutes.value) {
    return { top: `${gridHeight.value}px`, transform: 'translateY(-100%)' }
  }
  return {
    top: `${(mark.minute - startMinutes.value) * minuteHeight}px`,
    transform: 'translateY(-50%)',
  }
}
</script>

<template>
  <section class="card shadow-sm mb-3 academic-schedule-card" aria-labelledby="student-schedule-title">
    <div class="card-body">
      <div class="d-flex flex-wrap align-items-center justify-content-between gap-2 mb-2">
        <h2 id="student-schedule-title" class="h5 mb-0">Horario del estudiante</h2>
        <span
          v-if="!academicContext.load_error && academicContext.estado_cobertura !== 'COMPLETA'"
          class="badge text-bg-warning"
        >
          {{ coverageLabels[academicContext.estado_cobertura] }}
        </span>
      </div>

      <div v-if="academicContext.load_error" class="alert alert-warning mb-0" role="status">
        {{ academicContext.load_error }}
      </div>

      <template v-else>
        <p v-if="academicContext.contexto" class="small text-body-secondary mb-2">
          {{ academicContext.contexto.programas?.join(', ') || 'Programa no informado' }}
        </p>
        <details v-if="academicContext.contexto" class="schedule-data-details mb-3">
          <summary>Información de los datos</summary>
          <div class="schedule-data-detail-body">
            <p class="schedule-context-line mb-2">
              <span>{{ coverageLabels[academicContext.estado_cobertura] }}</span>
              <span>Fuente: {{ academicContext.contexto.fuente }}</span>
              <span>Actualizado: {{ formatDateTime(academicContext.contexto.consultado_en) }}</span>
              <span v-if="academicContext.antiguedad_horas !== null">
                {{ academicContext.antiguedad_horas }} h de antigüedad
              </span>
            </p>
            <p class="mb-0">
              El horario refleja la última importación disponible y no cambia en tiempo real
              mientras revisas el caso.
            </p>
          </div>
        </details>

        <div
          v-for="warning in academicContext.advertencias"
          :key="warning"
          class="alert alert-warning py-2"
          role="status"
        >
          {{ warning }}
        </div>

        <div v-if="scheduleEvents.length" class="weekly-timetable-scroll">
          <div
            class="weekly-timetable"
            :style="{ '--schedule-days': visibleDays.length }"
          >
            <div class="weekly-timetable-head">
              <span aria-hidden="true" />
              <strong v-for="day in visibleDays" :key="day">{{ dayLabels[day] }}</strong>
            </div>
            <div class="weekly-timetable-body">
              <div class="schedule-time-axis" :style="{ height: `${gridHeight}px` }">
                <span
                  v-for="mark in timeMarks"
                  :key="mark.minute"
                  :style="markStyle(mark)"
                >
                  {{ mark.label }}
                </span>
              </div>
              <div
                v-for="day in visibleDays"
                :key="day"
                class="schedule-day-column"
                :style="{ height: `${gridHeight}px` }"
              >
                <article
                  v-for="block in blocksForDay(day)"
                  :key="`${block.kind}-${block.enrollment?.id || block.section.id}-${block.id}`"
                  class="schedule-event"
                  :class="[
                    block.kind === 'registered'
                      ? `schedule-color-${block.enrollmentIndex % 6}`
                      : 'schedule-event-proposed',
                    { 'schedule-event-conflict': block.conflicts?.length },
                  ]"
                  :style="blockStyle(block)"
                  :title="block.kind === 'registered'
                    ? `${block.enrollment.seccion.curso.codigo}: ${formatTime(block.hora_inicio)}–${formatTime(block.hora_fin)}`
                    : `Propuesta ${block.section.curso?.codigo || ''}: ${formatTime(block.hora_inicio)}–${formatTime(block.hora_fin)}`"
                >
                  <strong v-if="block.kind === 'registered'">
                    {{ block.enrollment.seccion.curso.codigo }}
                  </strong>
                  <strong v-else>{{ block.section.curso?.codigo || 'Propuesta' }}</strong>
                  <span>{{ formatTime(block.hora_inicio) }}–{{ formatTime(block.hora_fin) }}</span>
                  <small>
                    NRC {{ block.kind === 'registered'
                      ? block.enrollment.seccion.nrc
                      : block.section.nrc }}
                  </small>
                  <small v-if="block.conflicts?.length" class="schedule-event-conflict-label">
                    Cruce: {{ block.conflicts.join(', ') }}
                  </small>
                </article>
              </div>
            </div>
          </div>
        </div>

        <p v-else-if="academicContext.inscripciones.length" class="alert alert-warning mb-3">
          Las inscripciones importadas no tienen bloques de horario utilizables.
        </p>

        <div v-if="academicContext.inscripciones.length" class="schedule-legend mt-3">
          <div
            v-for="(enrollment, index) in academicContext.inscripciones"
            :key="enrollment.id"
            class="schedule-legend-item"
          >
            <span class="schedule-dot" :class="`schedule-color-${index % 6}`" />
            <span>
              <strong>{{ enrollment.seccion.curso.codigo }}</strong>
              {{ enrollment.seccion.curso.nombre }}
              <small class="d-block text-body-secondary">
                NRC {{ enrollment.seccion.nrc }} · {{ enrollment.estado_banner }}
                <template v-if="!enrollment.seccion.horarios.length"> · horario desconocido</template>
              </small>
            </span>
          </div>
        </div>

        <p v-else class="text-body-secondary mb-0">
          No hay inscripciones visibles en la última importación.
          <template v-if="academicContext.estado_cobertura === 'COMPLETA'">
            La fuente reportó que la lista está completa.
          </template>
        </p>
      </template>
    </div>
  </section>
</template>
