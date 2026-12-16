<script setup>
import { humanize, pendingLabels, stateBadgeClass } from '../../caseLabels'

defineProps({
  error: {
    type: String,
    default: '',
  },
  items: {
    type: Array,
    required: true,
  },
  loading: {
    type: Boolean,
    default: false,
  },
  selectedId: {
    type: Number,
    default: undefined,
  },
})

const emit = defineEmits(['select'])

function preferredSections(item) {
  return item.secciones_preferidas?.length
    ? item.secciones_preferidas
    : (item.seccion_preferida ? [item.seccion_preferida] : [])
}
</script>

<template>
  <div v-if="error" class="alert alert-danger m-3" role="alert">{{ error }}</div>
  <div v-else-if="loading" class="d-flex align-items-center gap-2 p-4" role="status">
    <span class="spinner-border spinner-border-sm" aria-hidden="true" />
    Cargando bandeja…
  </div>
  <div v-else-if="!items.length" class="p-4 text-body-secondary" role="status">
    No hay solicitudes que coincidan con los filtros.
  </div>
  <div v-else class="list-group list-group-flush">
    <button
      v-for="item in items"
      :key="item.id"
      type="button"
      class="list-group-item list-group-item-action coordinator-case-item"
      :class="{ active: item.id === selectedId }"
      :aria-current="item.id === selectedId ? 'true' : undefined"
      @click="emit('select', item.id)"
    >
      <span class="d-flex align-items-center justify-content-between gap-2">
        <strong>{{ item.codigo_publico }}</strong>
        <span class="badge" :class="stateBadgeClass(item.estado)">
          {{ humanize(item.estado) }}
        </span>
      </span>
      <span class="d-block mt-2 fw-semibold text-truncate">
        {{ item.estudiante.usuario?.nombre || item.estudiante.nombre_demo }}
      </span>
      <span class="d-block text-truncate">
        {{ item.curso.codigo }} — {{ item.curso.nombre }}
      </span>
      <small v-if="preferredSections(item).length" class="d-block mt-1">
        <span v-for="section in preferredSections(item)" :key="section.id" class="me-2">
          NRC {{ section.nrc }} · {{ humanize(section.componente) }}
        </span>
      </small>
      <small v-else class="d-block mt-1">Sin sección preferida</small>
      <span
        v-if="item.novedad"
        class="badge rounded-pill text-bg-warning mt-2 align-self-start coordinator-novelty-badge"
      >
        {{ item.novedad.etiqueta }}
      </span>
      <small class="d-block mt-2" :class="item.id === selectedId ? '' : 'text-body-secondary'">
        {{ pendingLabels[item.accion_pendiente]
          || new Date(item.actualizado_en).toLocaleString() }}
      </small>
    </button>
  </div>
</template>
