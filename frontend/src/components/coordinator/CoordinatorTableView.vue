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
})

const emit = defineEmits(['select'])

function selectCase(item) {
  emit('select', item.id)
}

function preferredSections(item) {
  return item.secciones_preferidas?.length
    ? item.secciones_preferidas
    : (item.seccion_preferida ? [item.seccion_preferida] : [])
}
</script>

<template>
  <div v-if="error" class="alert alert-danger" role="alert">{{ error }}</div>
  <div v-else-if="loading" class="card shadow-sm">
    <div class="card-body d-flex align-items-center gap-2" role="status">
      <span class="spinner-border spinner-border-sm" aria-hidden="true" />
      Cargando bandeja…
    </div>
  </div>
  <div v-else-if="!items.length" class="alert alert-light border" role="status">
    No hay solicitudes que coincidan con los filtros.
  </div>
  <div v-else class="card shadow-sm overflow-hidden">
    <div class="table-responsive">
      <table class="table table-hover align-middle mb-0 coordinator-table">
        <thead class="table-light">
          <tr>
            <th scope="col">Solicitud</th>
            <th scope="col">Estado y siguiente acción</th>
            <th scope="col">Responsable</th>
            <th scope="col">Actualización</th>
          </tr>
        </thead>
        <tbody>
          <tr
            v-for="item in items"
            :key="item.id"
            class="coordinator-table-row"
            role="link"
            tabindex="0"
            :aria-label="`Abrir ${item.codigo_publico}`"
            @click="selectCase(item)"
            @keydown.enter="selectCase(item)"
            @keydown.space.prevent="selectCase(item)"
          >
            <td class="coordinator-request-cell">
              <span class="d-block fw-semibold">
                {{ item.curso.codigo }} — {{ item.curso.nombre }}
              </span>
              <span class="d-block">
                {{ item.estudiante.usuario?.nombre || item.estudiante.nombre_demo }}
              </span>
              <small class="d-flex flex-wrap gap-2 text-body-secondary mt-1">
                <code>{{ item.codigo_publico }}</code>
                <span>{{ item.estudiante.codigo_demo }}</span>
                <span v-for="section in preferredSections(item)" :key="section.id">
                  NRC {{ section.nrc }} · {{ humanize(section.componente) }}
                </span>
                <span>{{ item.periodo.nombre }}</span>
              </small>
              <span
                v-if="item.novedad"
                class="badge rounded-pill text-bg-warning mt-2 coordinator-novelty-badge"
              >
                {{ item.novedad.etiqueta }}
              </span>
            </td>
            <td>
              <span class="badge" :class="stateBadgeClass(item.estado)">
                {{ humanize(item.estado) }}
              </span>
              <small class="d-block mt-2 text-body-secondary">
                {{ pendingLabels[item.accion_pendiente] || 'Sin acciones pendientes' }}
              </small>
            </td>
            <td>{{ item.responsable?.nombre || 'Sin asignar' }}</td>
            <td class="text-nowrap">
              {{ new Date(item.actualizado_en).toLocaleString() }}
            </td>
          </tr>
        </tbody>
      </table>
    </div>
  </div>
</template>
