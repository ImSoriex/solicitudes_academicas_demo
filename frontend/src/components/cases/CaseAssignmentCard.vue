<script setup>
import { computed, ref, watch } from 'vue'
import { useRequestsStore } from '../../stores/requests'

const props = defineProps({
  caseItem: {
    type: Object,
    required: true,
  },
  open: {
    type: Boolean,
    default: false,
  },
})

const emit = defineEmits(['assigned', 'close'])
const requests = useRequestsStore()
const available = ref(false)
const candidates = ref([])
const error = ref('')
const loading = ref(false)
const selectedId = ref('')
const submitting = ref(false)
let sequence = 0

const currentId = computed(() => props.caseItem.responsable_id ?? null)
const selectedValue = computed(() => (
  selectedId.value === '' ? null : Number(selectedId.value)
))
const changed = computed(() => selectedValue.value !== currentId.value)

watch(
  () => [props.caseItem.id, props.caseItem.version, props.caseItem.responsable_id],
  () => load(),
  { immediate: true },
)

async function load() {
  const currentSequence = ++sequence
  loading.value = true
  available.value = false
  error.value = ''
  selectedId.value = props.caseItem.responsable_id == null
    ? ''
    : String(props.caseItem.responsable_id)
  try {
    const data = await requests.loadEligibleAssignees(props.caseItem.id)
    if (currentSequence !== sequence) return
    candidates.value = data
    available.value = true
  } catch (exception) {
    if (currentSequence !== sequence) return
    if (exception?.status !== 404) {
      error.value = exception instanceof Error
        ? exception.message
        : 'No se pudo cargar la asignación'
      available.value = true
    }
  } finally {
    if (currentSequence === sequence) loading.value = false
  }
}

async function submit() {
  if (!changed.value || submitting.value) return
  submitting.value = true
  error.value = ''
  try {
    const updated = await requests.assignCase(props.caseItem.id, {
      version: props.caseItem.version,
      responsable_id: selectedValue.value,
    })
    emit('assigned', updated)
  } catch (exception) {
    error.value = exception instanceof Error
      ? exception.message
      : 'No se pudo cambiar la asignación'
  } finally {
    submitting.value = false
  }
}
</script>

<template>
  <div
    v-if="open && available"
    class="modal d-block case-assignment-modal"
    tabindex="-1"
    role="dialog"
    aria-modal="true"
    aria-labelledby="case-assignment-title"
    @click.self="emit('close')"
  >
    <div class="modal-dialog modal-dialog-centered">
      <div class="modal-content">
        <div class="modal-header align-items-start">
          <div>
            <span class="eyebrow">Responsabilidad operativa</span>
            <h2 id="case-assignment-title" class="modal-title h5 mt-1 mb-0">
              Asignar o transferir este caso
            </h2>
          </div>
          <button
            type="button"
            class="btn-close"
            aria-label="Cerrar"
            :disabled="submitting"
            @click="emit('close')"
          />
        </div>

        <form @submit.prevent="submit">
          <div class="modal-body">
            <p class="small text-body-secondary">
              Este cambio afecta únicamente este caso y prevalece sobre el reparto automático.
              Solo aparecen personas con acceso vigente a esta unidad.
            </p>

            <div v-if="error" class="alert alert-danger py-2" role="alert">
              {{ error }}
            </div>

            <label class="form-label mb-0" for="case-responsible">
              Persona responsable
              <select
                id="case-responsible"
                v-model="selectedId"
                class="form-select mt-1"
                :disabled="loading || submitting"
              >
                <option value="">Sin asignar</option>
                <option
                  v-for="candidate in candidates"
                  :key="candidate.id"
                  :value="String(candidate.id)"
                >
                  {{ candidate.nombre }}{{ candidate.es_coordinador_titular
                    ? ' · Coordinador titular'
                    : '' }}
                </option>
              </select>
            </label>
          </div>

          <div class="modal-footer">
            <span v-if="loading" class="spinner-border spinner-border-sm me-auto" role="status">
              <span class="visually-hidden">Cargando responsables…</span>
            </span>
            <button
              type="button"
              class="btn btn-outline-secondary"
              :disabled="submitting"
              @click="emit('close')"
            >
              Cancelar
            </button>
            <button
              type="submit"
              class="btn btn-danger"
              :disabled="!changed || loading || submitting"
            >
              {{ submitting ? 'Guardando…' : 'Guardar asignación' }}
            </button>
          </div>
        </form>
      </div>
    </div>
  </div>
  <div v-if="open && available" class="modal-backdrop fade show" />
</template>
