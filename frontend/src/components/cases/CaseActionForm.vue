<script setup>
import {
  actionDetailLabels,
  actionLabels,
  resultOptions,
  sourceOptions,
} from '../../caseLabels'

defineProps({
  action: {
    type: String,
    required: true,
  },
})

const detail = defineModel('detail', { type: String, default: '' })
const result = defineModel('result', { type: String, default: '' })
const resultSource = defineModel('resultSource', { type: String, default: '' })
const emit = defineEmits(['cancel', 'submit'])
</script>

<template>
  <form class="case-action-form border-top mt-4 pt-3 d-grid gap-3" @submit.prevent="emit('submit')">
    <h3 class="h6 mb-0">{{ actionLabels[action] }}</h3>

    <template v-if="action === 'CERRAR'">
      <label class="form-label mb-0">
        Resultado
        <select v-model="result" class="form-select mt-1" required>
          <option disabled value="">Selecciona</option>
          <option
            v-for="option in resultOptions"
            :key="option[0]"
            :value="option[0]"
          >
            {{ option[1] }}
          </option>
        </select>
      </label>

      <label class="form-label mb-0">
        Fuente del resultado
        <select v-model="resultSource" class="form-select mt-1" required>
          <option disabled value="">Selecciona</option>
          <option
            v-for="option in sourceOptions"
            :key="option[0]"
            :value="option[0]"
          >
            {{ option[1] }}
          </option>
        </select>
      </label>
    </template>

    <label class="form-label mb-0">
      {{ actionDetailLabels[action] || 'Detalle' }}
      <textarea
        v-model="detail"
        class="form-control mt-1"
        :minlength="action === 'REPORTAR_INSCRIPCION_LOGRADA' ? undefined : 3"
        :required="action !== 'REPORTAR_INSCRIPCION_LOGRADA'"
      />
    </label>

    <p
      v-if="action === 'REPORTAR_INSCRIPCION_LOGRADA'"
      class="small text-body-secondary mb-0"
    >
      El resultado se registrará como declaración del estudiante, no como
      verificación de Banner.
    </p>

    <p
      v-if="['PEDIR_ACLARACION', 'ESPERA_INSCRIPCION'].includes(action)"
      class="small text-body-secondary mb-0"
    >
      El estudiante podrá consultar este texto en la acción pendiente y en el
      historial del caso.
    </p>

    <p
      v-if="action === 'REGISTRAR_GESTION'"
      class="small text-body-secondary mb-0"
    >
      Esta nota es interna y no será visible para el estudiante.
    </p>

    <div class="d-flex flex-wrap gap-2">
      <button type="submit" class="btn btn-primary">Confirmar</button>
      <button type="button" class="btn btn-outline-secondary" @click="emit('cancel')">
        Volver
      </button>
    </div>
  </form>
</template>
