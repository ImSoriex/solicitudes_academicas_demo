<script setup>
import { computed, ref } from 'vue'
import { humanize } from '../../caseLabels'
import { useRequestsStore } from '../../stores/requests'
import SectionCapacitySummary from './SectionCapacitySummary.vue'
import SectionSchedule from './SectionSchedule.vue'

const props = defineProps({
  alternative: {
    type: Object,
    required: true,
  },
  caseItem: {
    type: Object,
    required: true,
  },
  isCoordinator: {
    type: Boolean,
    default: false,
  },
})

const emit = defineEmits(['updated'])
const requests = useRequestsStore()
const mode = ref('')
const explanation = ref('')
const error = ref('')
const saving = ref(false)

const isPending = computed(() => props.alternative.estado === 'PENDIENTE')
const studentCanAnswer = computed(() => (
  !props.isCoordinator
  && isPending.value
  && props.caseItem.accion_pendiente === 'ESTUDIANTE_RESPONDER_ALTERNATIVA'
))
const coordinatorCanWithdraw = computed(() => (
  props.isCoordinator
  && isPending.value
  && props.caseItem.acciones_disponibles.includes('PROPONER_ALTERNATIVA')
))
const badgeClass = computed(() => ({
  PENDIENTE: 'text-bg-warning',
  ACEPTADA: 'text-bg-success',
  RECHAZADA: 'text-bg-danger',
  RETIRADA: 'text-bg-secondary',
  SUPERADA: 'text-bg-secondary',
}[props.alternative.estado] || 'text-bg-secondary'))
const visibleWarnings = computed(() => {
  if (props.isCoordinator) return props.alternative.advertencias
  return props.alternative.advertencias
    .filter((warning) => !(
      /fuente y corte|corte académico|datos académicos fueron actualizados|antigüedad de los datos académicos/i.test(warning)
    ))
    .map((warning) => warning.replace(
      /en el último corte/gi,
      'según los datos disponibles',
    ))
})

function reset() {
  mode.value = ''
  explanation.value = ''
  error.value = ''
}

function capacityLabel(section) {
  if (section.cupos_disponibles == null) return 'disponibilidad desconocida'
  if (section.cupos_disponibles > 0) {
    return `${section.cupos_disponibles} disponible${section.cupos_disponibles === 1 ? '' : 's'}`
  }
  if (section.cupos_disponibles === 0) return 'sin cupos publicados'
  return `${Math.abs(section.cupos_disponibles)} sobre el cupo publicado`
}

async function answer(decision) {
  error.value = ''
  saving.value = true
  try {
    await requests.answerAlternative(props.alternative.id, {
      version: props.caseItem.version,
      decision,
      explicacion: explanation.value.trim(),
    })
    reset()
    emit('updated')
  } catch (exception) {
    error.value = exception instanceof Error
      ? exception.message
      : 'No se pudo responder la alternativa'
  } finally {
    saving.value = false
  }
}

async function withdraw() {
  error.value = ''
  saving.value = true
  try {
    await requests.withdrawAlternative(props.alternative.id, {
      version: props.caseItem.version,
      detalle: explanation.value.trim(),
    })
    reset()
    emit('updated')
  } catch (exception) {
    error.value = exception instanceof Error
      ? exception.message
      : 'No se pudo retirar la alternativa'
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <article class="card shadow-sm mb-3 alternative-card" :class="`alternative-${alternative.estado.toLowerCase()}`">
    <div class="card-body">
      <div class="d-flex flex-wrap align-items-start justify-content-between gap-2 mb-3">
        <div>
          <span class="eyebrow">Alternativa #{{ alternative.id }}</span>
          <h2 class="h5 mt-1 mb-1">
            {{ alternative.tipo === 'MISMO_CURSO' ? 'Combinación del curso solicitado' : 'Otra materia' }}
          </h2>
          <p class="small text-body-secondary mb-0">
            Propuesta por {{ alternative.proponente.nombre }} ·
            {{ new Date(alternative.creado_en).toLocaleString('es-EC') }}
          </p>
        </div>
        <span class="badge" :class="badgeClass">{{ humanize(alternative.estado) }}</span>
      </div>

      <p class="preserve-lines">{{ alternative.explicacion }}</p>

      <div class="alternative-components mb-3">
        <section
          v-for="component in alternative.componentes"
          :key="component.seccion_id"
          class="border rounded p-3"
        >
          <strong>
            {{ component.seccion.curso.codigo }} · NRC {{ component.seccion.nrc }}
          </strong>
          <span class="d-block small text-body-secondary">
            {{ humanize(component.seccion.componente) }}<template v-if="!isCoordinator"> · {{ capacityLabel(component.seccion) }}</template>
          </span>
          <span v-if="isCoordinator" class="d-block small text-body-secondary">
            Liga {{ component.seccion.liga_nrc || 'sin código' }}
            <template v-if="component.seccion.liga_rel">
              · requiere {{ component.seccion.liga_rel }}
            </template>
          </span>
          <SectionSchedule :schedules="component.seccion.horarios || []" class="mt-2" />
          <SectionCapacitySummary
            v-if="isCoordinator"
            :section="component.seccion"
            class="mt-3"
          />
        </section>
      </div>

      <div v-if="visibleWarnings.length" class="alert alert-warning py-2">
        <strong>Advertencias observadas al publicar</strong>
        <ul class="mb-0 mt-2">
          <li v-for="warning in visibleWarnings" :key="warning">{{ warning }}</li>
        </ul>
      </div>

      <p v-if="isCoordinator" class="small text-body-secondary mb-2">
        Contexto: {{ alternative.cobertura_contexto || 'SIN_DATOS' }} ·
        {{ alternative.fuente_contexto || 'sin fuente' }} ·
        {{ alternative.corte_contexto_en
          ? new Date(alternative.corte_contexto_en).toLocaleString('es-EC')
          : 'sin fecha de corte' }}
      </p>
      <p v-else-if="alternative.corte_contexto_en" class="small text-body-secondary mb-2">
        Datos actualizados el
        {{ new Date(alternative.corte_contexto_en).toLocaleString('es-EC') }}
      </p>
      <p v-if="alternative.requiere_gestion_previa" class="small fw-semibold">
        Coordinación debe realizar una gestión antes del intento de inscripción.
      </p>
      <p v-if="alternative.respuesta_estudiante" class="border-start border-3 ps-3 preserve-lines">
        <strong>Respuesta del estudiante:</strong> {{ alternative.respuesta_estudiante }}
      </p>

      <div v-if="error" class="alert alert-danger" role="alert">{{ error }}</div>

      <div v-if="studentCanAnswer && !mode" class="d-flex flex-wrap gap-2">
        <button type="button" class="btn btn-primary" :disabled="saving" @click="answer('ACEPTAR')">
          Aceptar alternativa
        </button>
        <button type="button" class="btn btn-outline-secondary" @click="mode = 'reject'">
          No me sirve
        </button>
      </div>

      <button
        v-if="coordinatorCanWithdraw && !mode"
        type="button"
        class="btn btn-outline-secondary btn-sm"
        @click="mode = 'withdraw'"
      >
        Retirar propuesta
      </button>

      <form
        v-if="mode === 'reject' || mode === 'withdraw'"
        class="border-top mt-3 pt-3"
        @submit.prevent="mode === 'reject' ? answer('RECHAZAR') : withdraw()"
      >
        <label class="form-label d-block">
          {{ mode === 'reject' ? 'Explica por qué no te sirve' : 'Motivo del retiro' }}
          <textarea
            v-model="explanation"
            class="form-control mt-1"
            minlength="3"
            maxlength="2000"
            required
          />
        </label>
        <div class="d-flex flex-wrap gap-2">
          <button type="submit" class="btn btn-primary" :disabled="saving">
            {{ saving ? 'Guardando…' : 'Confirmar' }}
          </button>
          <button type="button" class="btn btn-outline-secondary" @click="reset">Volver</button>
        </div>
      </form>
    </div>
  </article>
</template>
