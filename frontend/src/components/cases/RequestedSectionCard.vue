<script setup>
import { computed } from 'vue'
import { humanize } from '../../caseLabels'
import SectionCapacitySummary from './SectionCapacitySummary.vue'
import SectionSchedule from './SectionSchedule.vue'

const props = defineProps({
  section: { type: Object, default: null },
  sections: { type: Array, default: () => [] },
  isCoordinator: { type: Boolean, default: false },
})

const requestedSections = computed(() => (
  props.sections.length ? props.sections : (props.section ? [props.section] : [])
))

function availabilityLabel(section) {
  const value = section.cupos_disponibles
  if (value == null) return 'Sin dato'
  if (value > 0) return `${value} disponible${value === 1 ? '' : 's'}`
  if (value === 0) return 'Sin cupos publicados'
  return `${Math.abs(value)} sobre el cupo publicado`
}

</script>

<template>
  <section class="card shadow-sm mb-3 requested-section-card" aria-labelledby="requested-section-title">
    <div class="card-body">
      <h2 id="requested-section-title" class="h5 mb-3">
        {{ requestedSections.length === 1 ? 'Sección solicitada' : 'Secciones solicitadas' }}
      </h2>
      <p v-if="!requestedSections.length" class="text-body-secondary mb-0">
        El estudiante no indicó una sección específica.
      </p>
      <article
        v-for="(item, index) in requestedSections"
        :key="item.id"
        class="requested-section-item"
        :class="{ 'border-top pt-3 mt-3': index > 0 }"
      >
        <div class="d-flex flex-wrap align-items-start justify-content-between gap-2 mb-3">
          <p class="mb-0">
            <strong>NRC {{ item.nrc }}</strong>
            <span class="text-body-secondary"> · {{ humanize(item.componente) }}</span>
            <small
              v-if="isCoordinator && (item.liga_nrc || item.liga_rel)"
              class="d-block text-body-secondary"
            >
              Liga {{ item.liga_nrc || '—' }}
              <template v-if="item.liga_rel"> · requiere {{ item.liga_rel }}</template>
            </small>
          </p>
          <span
            class="badge"
            :class="item.cupos_disponibles > 0 ? 'text-bg-success' : 'text-bg-warning'"
          >
            {{ availabilityLabel(item) }}
          </span>
        </div>
        <SectionSchedule :schedules="item.horarios || []" class="mb-3" />
        <SectionCapacitySummary
          :section="item"
          :show-physical="isCoordinator"
          :show-assessment="false"
          class="mb-2"
        />
        <small v-if="item.consultado_en && !isCoordinator" class="text-body-secondary">
          Datos actualizados el {{ new Date(item.consultado_en).toLocaleString('es-EC') }}
        </small>
      </article>
    </div>
  </section>
</template>
