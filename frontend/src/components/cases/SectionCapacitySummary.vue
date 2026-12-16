<script setup>
import { computed } from 'vue'

const props = defineProps({
  section: {
    type: Object,
    required: true,
  },
  showPhysical: {
    type: Boolean,
    default: true,
  },
  showAssessment: {
    type: Boolean,
    default: true,
  },
})

function valueOrUnknown(value) {
  return value ?? '—'
}

const manageableMargin = computed(() => {
  const capacity = props.section.capacidad_fisica
  const offered = props.section.cupo_publicado
  const occupied = props.section.inscritos
  if (capacity == null || offered == null || occupied == null) return null
  return capacity - Math.max(offered, occupied)
})

const assessment = computed(() => {
  const available = props.section.cupos_disponibles
  if (available == null) {
    return {
      kind: 'neutral',
      text: 'No hay datos suficientes para confirmar la disponibilidad.',
    }
  }
  if (available > 0) {
    return {
      kind: 'success',
      text: `${available} cupo${available === 1 ? '' : 's'} disponible${available === 1 ? '' : 's'} para inscripción inmediata.`,
    }
  }
  if (manageableMargin.value == null) {
    return {
      kind: 'warning',
      text: 'No hay cupos disponibles y falta la capacidad física para decidir la gestión.',
    }
  }
  if (manageableMargin.value > 0) {
    return {
      kind: 'warning',
      text: `Requiere gestión: pueden habilitarse hasta ${manageableMargin.value} cupos efectivos sin superar la capacidad física.`,
    }
  }
  return {
    kind: 'danger',
    text: 'No hay cupos disponibles ni margen para ampliar la oferta; conviene elegir otra alternativa.',
  }
})
</script>

<template>
  <div class="section-capacity-summary">
    <dl class="section-capacity-grid mb-2">
      <div><dt>Disponibles</dt><dd>{{ valueOrUnknown(section.cupos_disponibles) }}</dd></div>
      <div><dt>Ocupados</dt><dd>{{ valueOrUnknown(section.inscritos) }}</dd></div>
      <div><dt>Ofertados</dt><dd>{{ valueOrUnknown(section.cupo_publicado) }}</dd></div>
      <div v-if="showPhysical">
        <dt>Capacidad física</dt><dd>{{ valueOrUnknown(section.capacidad_fisica) }}</dd>
      </div>
    </dl>
    <p
      v-if="showAssessment"
      class="capacity-assessment mb-0"
      :class="`capacity-assessment-${assessment.kind}`"
    >
      {{ assessment.text }}
    </p>
  </div>
</template>
