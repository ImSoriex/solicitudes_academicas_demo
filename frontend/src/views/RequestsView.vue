<script setup>
import { storeToRefs } from 'pinia'
import { computed, onMounted, ref } from 'vue'
import { humanize, stateBadgeClass } from '../caseLabels'
import { useRequestsStore } from '../stores/requests'

const requests = useRequestsStore()
const { ownItems } = storeToRefs(requests)
const error = ref('')
const pendingLabels = {
  COORDINACION_REVISAR: 'Debe actuar coordinación',
  ESTUDIANTE_ACLARAR: 'Debes responder una aclaración',
  COORDINACION_GESTIONAR: 'Debe actuar coordinación',
  ESTUDIANTE_INSCRIBIR: 'Debes intentar inscribirte',
  ESTUDIANTE_RESPONDER_ALTERNATIVA: 'Debes responder la alternativa',
}
const periodGroups = computed(() => {
  const groups = new Map()
  for (const item of ownItems.value) {
    if (!groups.has(item.periodo.id)) {
      groups.set(item.periodo.id, {
        period: item.periodo,
        items: [],
      })
    }
    groups.get(item.periodo.id).items.push(item)
  }
  return [...groups.values()]
})

function pendingBadgeClass(action) {
  return action?.startsWith('ESTUDIANTE_')
    ? 'text-bg-primary'
    : 'text-bg-light border text-body'
}

function preferredSections(item) {
  return item.secciones_preferidas?.length
    ? item.secciones_preferidas
    : (item.seccion_preferida ? [item.seccion_preferida] : [])
}

onMounted(async () => {
  try {
    await requests.loadOwn()
  } catch (exception) {
    error.value = exception instanceof Error
      ? exception.message
      : 'No se pudieron cargar las solicitudes'
  }
})
</script>

<template>
  <section>
    <div class="d-flex flex-wrap align-items-start justify-content-between gap-3 mb-4">
      <div>
        <h1 class="h2 mb-1">Mis solicitudes</h1>
        <p class="text-body-secondary mb-0">
          Consulta el estado y la última actualización de cada caso.
        </p>
      </div>

      <RouterLink
        class="btn btn-danger btn-lg new-request-button"
        to="/solicitudes/nueva"
      >
        <i class="fa-solid fa-plus" aria-hidden="true"></i>
        <span>Nueva solicitud</span>
      </RouterLink>
    </div>

    <div v-if="error" class="alert alert-danger" role="alert">{{ error }}</div>
    <div v-else-if="!ownItems.length" class="alert alert-light border">
      Todavía no has creado solicitudes.
    </div>

    <section
      v-for="group in periodGroups"
      :key="group.period.id"
      class="request-period-group mb-5"
      :aria-labelledby="`period-${group.period.id}`"
    >
      <header class="request-period-heading d-flex flex-wrap align-items-center gap-2 mb-3">
        <h2 :id="`period-${group.period.id}`" class="h4 mb-0">{{ group.period.nombre }}</h2>
        <span class="badge rounded-pill text-bg-light border text-body">
          {{ group.period.codigo }}
        </span>
        <span class="small text-body-secondary">
          {{ group.items.length }} solicitud{{ group.items.length === 1 ? '' : 'es' }}
        </span>
      </header>

      <div class="case-card-grid">
        <RouterLink
          v-for="item in group.items"
          :key="item.id"
          :to="`/solicitudes/${item.id}`"
          class="card shadow-sm text-decoration-none text-body request-case-card"
        >
          <div class="card-body">
            <div class="d-flex flex-wrap align-items-center justify-content-between gap-2">
              <strong>{{ item.codigo_publico }}</strong>
              <span class="badge" :class="stateBadgeClass(item.estado)">
                {{ humanize(item.estado) }}
              </span>
            </div>
            <h3 class="h5 mt-3">{{ item.curso.codigo }} — {{ item.curso.nombre }}</h3>
            <p class="small text-body-secondary mb-2">
              <template v-if="preferredSections(item).length">
                <span v-for="section in preferredSections(item)" :key="section.id" class="me-2">
                  NRC {{ section.nrc }} · {{ humanize(section.componente) }}
                </span>
              </template>
              <template v-else>Sin sección preferida</template>
            </p>
            <p v-if="item.accion_pendiente" class="mb-3">
              <span class="badge" :class="pendingBadgeClass(item.accion_pendiente)">
                {{ pendingLabels[item.accion_pendiente] || humanize(item.accion_pendiente) }}
              </span>
            </p>
            <p class="text-truncate">{{ item.explicacion }}</p>
            <small class="text-body-secondary">
              Actualizada {{ new Date(item.actualizado_en).toLocaleString('es-EC') }}
            </small>
          </div>
        </RouterLink>
      </div>
    </section>
  </section>
</template>
