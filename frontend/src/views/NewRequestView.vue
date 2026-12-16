<script setup>
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import NewRequestUnitaryBox from '../components/NewRequestUnitaryBox.vue'
import { showErrorAlert, showSuccessAlert } from '../services/alerts'
import { useCatalogStore } from '../stores/catalog'
import { useRequestsStore } from '../stores/requests'

const router = useRouter()
const catalog = useCatalogStore()
const requests = useRequestsStore()

const error = ref('')
const fieldErrors = ref({
  periodId: '',
  requests: {},
})
const loading = ref(false)
const periodId = ref()
let nextItemId = 0

function createRequestItem() {
  nextItemId += 1
  return {
    id: nextItemId,
    courseId: undefined,
    sectionIds: [],
    explanation: '',
    collapsed: false,
  }
}

const requestItems = ref([createRequestItem()])

const selectedCourseIds = computed(() => requestItems.value
  .map((item) => item.courseId)
  .filter((courseId) => courseId !== undefined))

const availableCourseIds = computed(() => new Set(
  catalog.sections
    .filter((section) => section.periodo_id === periodId.value)
    .map((section) => section.curso_id),
))

const availableCourses = computed(() => catalog.courses.filter(
  (course) => availableCourseIds.value.has(course.id),
))

const canAddItem = computed(() => (
  periodId.value !== undefined
  && requestItems.value.length < availableCourses.value.length
))

function selectedSections(item) {
  return catalog.sections.filter((section) => item.sectionIds.includes(section.id))
}

function itemIsComplete(item) {
  const itemSections = selectedSections(item)
  const availableLinkCodes = new Set(
    itemSections.map((section) => section.liga_nrc).filter(Boolean),
  )
  const components = itemSections.map(
    (section) => String(section.componente).trim().toUpperCase(),
  )
  return (
    item.courseId !== undefined
    && itemSections.length > 0
    && item.explanation.trim().length >= 10
    && new Set(components).size === components.length
    && !itemSections.some(
      (section) => section.liga_rel && !availableLinkCodes.has(section.liga_rel),
    )
  )
}

const incompleteRequestCount = computed(() => requestItems.value.filter(
  (item) => !itemIsComplete(item),
).length)

const canSubmit = computed(() => (
  periodId.value !== undefined
  && incompleteRequestCount.value === 0
  && !loading.value
))

onMounted(async () => {
  try {
    await catalog.load()
  } catch (exception) {
    error.value = exception instanceof Error
      ? exception.message
      : 'No se pudo cargar el catálogo'
  }
})

function addItem() {
  requestItems.value.forEach((item) => {
    if (itemIsComplete(item)) item.collapsed = true
  })
  requestItems.value.push(createRequestItem())
}

function removeItem(index) {
  if (requestItems.value.length === 1) {
    return
  }

  requestItems.value.splice(index, 1)
}

function clearPeriodError() {
  fieldErrors.value.periodId = ''
}

function clearItemError(itemId, field) {
  const itemErrors = fieldErrors.value.requests[itemId]
  if (!itemErrors?.[field]) return

  fieldErrors.value = {
    ...fieldErrors.value,
    requests: {
      ...fieldErrors.value.requests,
      [itemId]: {
        ...itemErrors,
        [field]: '',
      },
    },
  }
}

function validate() {
  const requestsErrors = {}
  let valid = true

  if (periodId.value === undefined) {
    fieldErrors.value.periodId = 'El periodo es obligatorio.'
    valid = false
  } else {
    fieldErrors.value.periodId = ''
  }

  requestItems.value.forEach((item) => {
    const itemErrors = {}
    if (item.courseId === undefined) {
      itemErrors.courseId = 'El curso es obligatorio.'
      valid = false
    }

    const explanation = item.explanation.trim()
    if (!explanation) {
      itemErrors.explanation = 'La explicación es obligatoria.'
      valid = false
    } else if (explanation.length < 10) {
      itemErrors.explanation = 'La explicación debe tener al menos 10 caracteres.'
      valid = false
    }

    const itemSections = catalog.sections.filter(
      (section) => item.sectionIds.includes(section.id),
    )
    if (!itemSections.length && item.courseId !== undefined) {
      itemErrors.sectionIds = 'Selecciona al menos una sección.'
      valid = false
    }

    const components = itemSections.map(
      (section) => section.componente.trim().toUpperCase(),
    )
    if (new Set(components).size !== components.length) {
      itemErrors.sectionIds = 'Selecciona como máximo una sección por componente.'
      valid = false
    } else {
      const availableLinkCodes = new Set(
        itemSections.map((section) => section.liga_nrc).filter(Boolean),
      )
      const missingLinkCodes = [...new Set(
        itemSections
          .map((section) => section.liga_rel)
          .filter((code) => code && !availableLinkCodes.has(code)),
      )]
      if (missingLinkCodes.length) {
        itemErrors.sectionIds = `Faltan las ligaduras: ${missingLinkCodes.join(', ')}.`
        valid = false
      }
    }

    requestsErrors[item.id] = itemErrors
    if (Object.values(itemErrors).some(Boolean)) item.collapsed = false
  })

  const selectedItems = requestItems.value.filter(
    (item) => item.courseId !== undefined,
  )
  const selectedIds = selectedItems.map((item) => item.courseId)
  if (new Set(selectedIds).size !== selectedIds.length) {
    valid = false
    selectedItems.forEach((item) => {
      if (selectedIds.filter((courseId) => courseId === item.courseId).length > 1) {
        requestsErrors[item.id].courseId = 'El curso está repetido en otra solicitud.'
      }
    })
  }

  fieldErrors.value = {
    periodId: fieldErrors.value.periodId,
    requests: requestsErrors,
  }
  return valid
}

async function submit() {
  error.value = ''
  if (!validate()) return

  loading.value = true

  try {
    const createdRequests = await requests.create({
      periodo_id: periodId.value,
      cursos: requestItems.value.map((item) => ({
        curso_id: item.courseId,
        seccion_preferida_ids: [...item.sectionIds],
        explicacion: item.explanation.trim(),
      })),
    })

    await showSuccessAlert(
      createdRequests.length === 1 ? 'Solicitud creada' : 'Solicitudes creadas',
      createdRequests.length === 1
        ? 'La solicitud se registró correctamente.'
        : `Se registraron correctamente ${createdRequests.length} solicitudes.`,
    )

    if (createdRequests.length === 1) {
      router.push(`/solicitudes/${createdRequests[0].id}`)
      return
    }

    router.push('/solicitudes')
  } catch (exception) {
    error.value = exception instanceof Error
      ? exception.message
      : 'No se pudieron crear las solicitudes'
    await showErrorAlert('No se pudo crear la solicitud', error.value)
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <section>
    <div class="mb-4">
      <div>
        <h1 class="h2 mb-1">Crear solicitudes</h1>
        <p class="text-body-secondary mb-0">
          Selecciona el periodo una vez y agrega una tarjeta por cada curso.
        </p>
      </div>
    </div>

    <form class="request-batch-form" novalidate @submit.prevent="submit">
      <div class="card shadow-sm period-card">
        <div class="card-body">
          <label class="form-label mb-0" for="request-period">
            Periodo <span class="required-indicator" aria-hidden="true">*</span>
            <span class="visually-hidden">(obligatorio)</span>
            <select
              id="request-period"
              v-model="periodId"
              class="form-select mt-1"
              :class="{ 'is-invalid': fieldErrors.periodId }"
              :aria-describedby="fieldErrors.periodId ? 'request-period-error' : undefined"
              :aria-invalid="Boolean(fieldErrors.periodId)"
              required
              @change="clearPeriodError"
            >
              <option disabled :value="undefined">Selecciona</option>
              <option
                v-for="period in catalog.periods"
                :key="period.id"
                :value="period.id"
              >
                {{ period.nombre }}
              </option>
            </select>
            <span
              v-if="fieldErrors.periodId"
              id="request-period-error"
              class="invalid-feedback d-block"
            >
              {{ fieldErrors.periodId }}
            </span>
          </label>
        </div>
      </div>

      <div class="request-items">
        <NewRequestUnitaryBox
          v-for="(item, index) in requestItems"
          :key="item.id"
          v-model="requestItems[index]"
          :can-remove="requestItems.length > 1"
          :courses="availableCourses"
          :errors="fieldErrors.requests[item.id]"
          :index="index"
          :period-id="periodId"
          :sections="catalog.sections"
          :selected-course-ids="selectedCourseIds"
          @field-change="clearItemError(item.id, $event)"
          @remove="removeItem(index)"
        />
      </div>

      <button
        type="button"
        class="btn btn-outline-secondary add-request-button"
        :disabled="!canAddItem"
        @click="addItem"
      >
        <i class="fa-solid fa-plus" aria-hidden="true"></i> Agregar solicitud
      </button>

      <div v-if="error" class="alert alert-danger mb-0" role="alert">
        {{ error }}
      </div>

      <div class="request-submit-row">
        <p class="mb-0">
          <strong>
            {{ requestItems.length }}
            {{ requestItems.length === 1 ? 'solicitud' : 'solicitudes' }}
          </strong>
          <span v-if="incompleteRequestCount">
            · {{ incompleteRequestCount }}
            {{ incompleteRequestCount === 1 ? 'incompleta' : 'incompletas' }}
            (requiere curso, mín. 1 sección y explicación).
          </span>
          <span v-else>· Listas para enviar.</span>
        </p>
        <button type="submit" class="btn btn-primary" :disabled="!canSubmit">
          {{ loading ? 'Enviando…' : 'Enviar solicitudes' }}
        </button>
      </div>
    </form>
  </section>
</template>
