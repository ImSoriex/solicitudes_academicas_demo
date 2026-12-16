<script setup>
import { computed } from 'vue'
import { humanize } from '../../caseLabels'

const props = defineProps({
  caseItem: {
    type: Object,
    required: true,
  },
})

const requestedSections = computed(() => (
  props.caseItem.secciones_preferidas?.length
    ? props.caseItem.secciones_preferidas
    : (props.caseItem.seccion_preferida ? [props.caseItem.seccion_preferida] : [])
))

function availabilityLabel(section) {
  const available = section.cupos_disponibles
  if (available == null) return 'Cupos sin dato'
  if (available > 0) return `${available} disponible${available === 1 ? '' : 's'}`
  if (available === 0) return 'Sin cupos publicados'
  return `${Math.abs(available)} sobre el cupo`
}
</script>

<template>
  <section class="card shadow-sm mb-3 alternative-request-summary" aria-labelledby="alternative-request-summary-title">
    <div class="card-body">
      <div class="alternative-request-copy">
        <h2 id="alternative-request-summary-title" class="alternative-request-label">
          Solicitud
        </h2>
        <p class="preserve-lines mb-0">{{ caseItem.explicacion }}</p>
      </div>

      <div class="alternative-request-sections">
        <h2 class="alternative-request-label">Solicitadas</h2>
        <p v-if="!requestedSections.length" class="text-body-secondary mb-0">
          Sin una sección específica
        </p>
        <div v-else class="alternative-request-section-list">
          <span
            v-for="section in requestedSections"
            :key="section.id"
            class="alternative-request-section"
          >
            <span>
              <strong>NRC {{ section.nrc }}</strong>
              <span class="text-body-secondary"> · {{ humanize(section.componente) }}</span>
            </span>
            <span
              class="badge"
              :class="section.cupos_disponibles > 0 ? 'text-bg-success' : 'text-bg-warning'"
            >
              {{ availabilityLabel(section) }}
            </span>
          </span>
        </div>
      </div>
    </div>
  </section>
</template>
