<script setup>
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import { api } from '../api'
import CourseSearchSelect from '../components/CourseSearchSelect.vue'
import {
  showConfirmAlert,
  showErrorAlert,
  showSuccessAlert,
  showTextInputConfirmAlert,
} from '../services/alerts'

const units = ref([])
const permissions = ref([])
const delegations = ref([])
const candidates = ref([])
const coordinatorCases = ref([])
const distribution = ref({ participants: [], courses: [], plan: null })
const selectedUnitId = ref('')
const assistantId = ref('')
const selectedPermissions = ref([])
const accessMode = ref('')
const editingId = ref(null)
const generalShares = ref({})
const courseGroups = ref([])
const distributionScope = ref('SOLO_NUEVAS')
const includeProtectedCases = ref(false)
const excludedCases = ref([])
const distributionPreview = ref(null)
const showUnchanged = ref(false)
const loading = ref(true)
const savingAccess = ref(false)
const savingDistribution = ref(false)
const previewingDistribution = ref(false)
const revoking = ref(false)
const error = ref('')
const distributionCard = ref(null)
const transferGuideOpen = ref(
  typeof window !== 'undefined'
    && window.localStorage.getItem('team-transfer-guide-open') === 'true',
)
let nextCourseGroupId = 1
let nextAssignmentId = 1

const openStates = new Set([
  'RECIBIDA',
  'EN_REVISION',
  'ESPERA_ESTUDIANTE',
  'ESPERA_GESTION',
  'ESPERA_INSCRIPCION',
])

const activeDelegations = computed(() => delegations.value.filter((item) => item.activa))
const historicalDelegations = computed(() => delegations.value.filter((item) => !item.activa))
const availableCandidates = computed(() => candidates.value.filter(
  (item) => !item.tiene_delegacion_activa,
))
const editingDelegation = computed(() => activeDelegations.value.find(
  (item) => item.id === editingId.value,
))
const ownerParticipant = computed(() => distribution.value.participants.find(
  (participant) => participant.es_coordinador_titular,
))
const teamMembers = computed(() => {
  const members = []
  if (ownerParticipant.value) {
    members.push({
      key: `owner-${ownerParticipant.value.id}`,
      user: ownerParticipant.value,
      permissions: permissions.value.map((permission) => permission.codigo),
      isOwner: true,
      delegation: null,
    })
  }
  for (const delegation of activeDelegations.value) {
    members.push({
      key: `delegation-${delegation.id}`,
      user: delegation.asistente,
      permissions: delegation.permisos,
      isOwner: false,
      delegation,
    })
  }
  return members
})
const hasOperationalPermission = computed(() => selectedPermissions.value.some(
  (code) => code !== 'VER_CASOS',
))
const canSubmitAccess = computed(() => (
  (accessMode.value === 'edit' || Boolean(assistantId.value))
  && selectedPermissions.value.length > 0
  && !savingAccess.value
))
const generalTotal = computed(() => distribution.value.participants.reduce(
  (total, participant) => total + Number(generalShares.value[participant.id] || 0),
  0,
))
const selectedCourseIds = computed(() => courseGroups.value
  .map((group) => group.courseId)
  .filter(Boolean))
const hasDuplicateCourse = computed(() => (
  new Set(selectedCourseIds.value).size !== selectedCourseIds.value.length
))
const distributionIssue = computed(() => {
  const shares = distribution.value.participants.map(
    (participant) => Number(generalShares.value[participant.id] || 0),
  )
  if (shares.some((value) => value < 0 || value > 100)) {
    return 'Cada porcentaje general debe estar entre 0% y 100%.'
  }
  if (!shares.some((value) => value > 0) || generalTotal.value !== 100) {
    return `Completa el reparto general al 100% (actual: ${generalTotal.value}%).`
  }
  if (hasDuplicateCourse.value) return 'Cada materia específica debe aparecer una sola vez.'
  for (const group of courseGroups.value) {
    if (!group.courseId) return 'Selecciona la materia de cada excepción.'
    const course = courseFor(group.courseId)
    if (!group.assignments.length) {
      return `Añade al menos un responsable en ${course?.codigo || 'la materia específica'}.`
    }
    const responsibleIds = group.assignments.map((assignment) => assignment.responsibleId)
    if (responsibleIds.some((id) => !id)) {
      return `Selecciona todos los responsables en ${course?.codigo || 'la materia específica'}.`
    }
    if (new Set(responsibleIds).size !== responsibleIds.length) {
      return `Una persona está repetida en ${course?.codigo || 'una materia específica'}.`
    }
    if (group.assignments.some((assignment) => (
      Number(assignment.percentage) <= 0 || Number(assignment.percentage) > 100
    ))) {
      return `Corrige los porcentajes de ${course?.codigo || 'la materia específica'}.`
    }
    const total = courseGroupTotal(group)
    if (total !== 100) {
      return total < 100
        ? `Completa el 100% en ${course?.codigo || 'la materia específica'} (falta ${100 - total}%).`
        : `Reduce ${course?.codigo || 'la materia específica'} al 100% (excede por ${total - 100}%).`
    }
  }
  return ''
})
const distributionValid = computed(() => !distributionIssue.value && !savingDistribution.value)
const canSaveDistribution = computed(() => (
  distributionValid.value
  && Boolean(distributionPreview.value)
  && !previewingDistribution.value
  && !savingDistribution.value
))
const distributionActionHint = computed(() => {
  if (distributionIssue.value) return distributionIssue.value
  if (!distributionPreview.value) return 'Revisa la distribución antes de guardar y aplicar el plan.'
  return ''
})
const unitOpenCases = computed(() => coordinatorCases.value.filter((item) => (
  String(item.unidad_id) === String(selectedUnitId.value) && openStates.has(item.estado)
)))
const consideredCases = computed(() => {
  if (distributionScope.value === 'SOLO_NUEVAS') return []
  return unitOpenCases.value.filter((item) => {
    if (distributionScope.value === 'SIN_ASIGNAR') return item.responsable_id == null
    if (!includeProtectedCases.value && item.asignacion_manual_protegida) return false
    return true
  })
})
const previewChangeCount = computed(() => distributionPreview.value?.movimientos.length || 0)
const previewNoChangeCount = computed(() => (
  (distributionPreview.value?.casos_sin_cambio || 0) + excludedCases.value.length
))
const previewConsideredCount = computed(() => (
  (distributionPreview.value?.casos_considerados || 0) + excludedCases.value.length
))
const unchangedCases = computed(() => {
  if (!distributionPreview.value) return []
  const changedIds = new Set(distributionPreview.value.movimientos.map(
    (movement) => movement.solicitud_id,
  ))
  const excludedIds = new Set(excludedCases.value.map((item) => item.id))
  return consideredCases.value.filter((item) => (
    !changedIds.has(item.id) && !excludedIds.has(item.id)
  ))
})
const previewRows = computed(() => {
  if (!distributionPreview.value) return []
  const rows = distributionPreview.value.movimientos.map((movement) => ({
    key: `movement-${movement.solicitud_id}`,
    kind: 'movement',
    movement,
  }))
  for (const excluded of excludedCases.value) {
    if (!excluded.movement) continue
    rows.push({
      key: `excluded-${excluded.id}`,
      kind: 'excluded',
      movement: excluded.movement,
    })
  }
  if (showUnchanged.value) {
    for (const item of unchangedCases.value) {
      rows.push({ key: `unchanged-${item.id}`, kind: 'unchanged', item })
    }
  }
  return rows
})
const projectedLoads = computed(() => {
  if (!distributionPreview.value) return []
  const counts = new Map(distribution.value.participants.map((participant) => [participant.id, 0]))
  let unassigned = 0
  for (const item of unitOpenCases.value) {
    if (item.responsable_id == null || !counts.has(item.responsable_id)) unassigned += 1
    else counts.set(item.responsable_id, counts.get(item.responsable_id) + 1)
  }
  for (const movement of distributionPreview.value.movimientos) {
    if (movement.responsable_actual_id == null || !counts.has(movement.responsable_actual_id)) {
      unassigned = Math.max(0, unassigned - 1)
    } else {
      counts.set(
        movement.responsable_actual_id,
        Math.max(0, counts.get(movement.responsable_actual_id) - 1),
      )
    }
    counts.set(
      movement.responsable_propuesto_id,
      (counts.get(movement.responsable_propuesto_id) || 0) + 1,
    )
  }
  const total = unitOpenCases.value.length || distributionPreview.value.casos_abiertos || 0
  const loads = distribution.value.participants.map((participant, index) => ({
    id: participant.id,
    name: participant.nombre,
    count: counts.get(participant.id) || 0,
    percent: total ? Math.round(((counts.get(participant.id) || 0) / total) * 100) : 0,
    tone: index % 4,
  }))
  if (unassigned > 0) {
    loads.push({
      id: 'unassigned',
      name: 'Sin responsable',
      count: unassigned,
      percent: total ? Math.round((unassigned / total) * 100) : 0,
      tone: 4,
    })
  }
  return loads
})

onMounted(async () => {
  loading.value = true
  try {
    const [unitResponse, permissionResponse] = await Promise.all([
      api.get('/coordinacion/unidades'),
      api.get('/coordinacion/delegaciones/potestades'),
    ])
    units.value = unitResponse.data
    permissions.value = permissionResponse.data
    if (units.value.length) selectedUnitId.value = String(units.value[0].id)
  } catch (exception) {
    error.value = exception instanceof Error
      ? exception.message
      : 'No se pudo cargar la administración del equipo'
  } finally {
    loading.value = false
  }
})

watch(selectedUnitId, async (value) => {
  resetAccessForm()
  if (value) await loadUnit()
})

watch(selectedPermissions, (value) => {
  const hasOperational = value.some((code) => code !== 'VER_CASOS')
  if (hasOperational && !value.includes('VER_CASOS')) {
    selectedPermissions.value = ['VER_CASOS', ...value]
  }
}, { deep: true })

watch(
  [generalShares, courseGroups, distributionScope, includeProtectedCases],
  () => {
    distributionPreview.value = null
    excludedCases.value = []
    showUnchanged.value = false
  },
  { deep: true, flush: 'sync' },
)

watch(transferGuideOpen, (value) => {
  if (typeof window !== 'undefined') {
    window.localStorage.setItem('team-transfer-guide-open', String(value))
  }
})

async function loadCoordinatorCases() {
  const first = await api.get('/coordinacion/solicitudes', {
    params: { page: 1, page_size: 100 },
  })
  const items = [...first.data.items]
  if (first.data.pages > 1) {
    const rest = await Promise.all(
      Array.from({ length: first.data.pages - 1 }, (_, index) => api.get(
        '/coordinacion/solicitudes',
        { params: { page: index + 2, page_size: 100 } },
      )),
    )
    for (const response of rest) items.push(...response.data.items)
  }
  coordinatorCases.value = items
}

async function loadUnit() {
  const unitId = Number(selectedUnitId.value)
  if (!unitId) return
  error.value = ''
  try {
    const [delegationResponse, candidateResponse, distributionResponse] = await Promise.all([
      api.get('/coordinacion/delegaciones', {
        params: { unidad_id: unitId, incluir_inactivas: true },
      }),
      api.get('/coordinacion/delegaciones/candidatos', {
        params: { unidad_id: unitId },
      }),
      api.get(`/coordinacion/unidades/${unitId}/distribucion`),
      loadCoordinatorCases(),
    ])
    delegations.value = delegationResponse.data
    candidates.value = candidateResponse.data
    hydrateDistribution(distributionResponse.data)
  } catch (exception) {
    error.value = exception instanceof Error
      ? exception.message
      : 'No se pudo cargar el equipo de esta unidad'
  }
}

function hydrateDistribution(data) {
  const courses = [...data.cursos]
  for (const rule of data.plan?.reglas || []) {
    if (rule.curso && !courses.some((course) => Number(course.id) === Number(rule.curso.id))) {
      courses.push(rule.curso)
    }
  }
  distribution.value = {
    participants: data.participantes,
    courses,
    plan: data.plan,
  }
  const shares = Object.fromEntries(data.participantes.map((item) => [item.id, 0]))
  const generalRules = data.plan?.reglas.filter((rule) => rule.curso_id === null) || []
  for (const rule of generalRules) shares[rule.responsable_id] = rule.porcentaje
  if (!generalRules.length && data.participantes.length) {
    const owner = data.participantes.find((item) => item.es_coordinador_titular)
      || data.participantes[0]
    shares[owner.id] = 100
  }
  generalShares.value = shares

  const groups = new Map()
  for (const rule of (data.plan?.reglas || []).filter((item) => item.curso_id !== null)) {
    if (!groups.has(rule.curso_id)) {
      groups.set(rule.curso_id, {
        key: nextCourseGroupId++,
        courseId: rule.curso_id,
        assignments: [],
      })
    }
    groups.get(rule.curso_id).assignments.push({
      key: nextAssignmentId++,
      responsibleId: String(rule.responsable_id),
      percentage: rule.porcentaje,
    })
  }
  courseGroups.value = [...groups.values()]
  distributionScope.value = 'SOLO_NUEVAS'
  includeProtectedCases.value = false
  excludedCases.value = []
  distributionPreview.value = null
}

function resetAccessForm() {
  accessMode.value = ''
  editingId.value = null
  assistantId.value = ''
  selectedPermissions.value = []
}

function startCreate() {
  resetAccessForm()
  accessMode.value = 'create'
  error.value = ''
}

function startEdit(delegation) {
  accessMode.value = 'edit'
  editingId.value = delegation.id
  assistantId.value = String(delegation.asistente_id)
  selectedPermissions.value = [...delegation.permisos]
  error.value = ''
}

function applyPermissionPreset(preset) {
  const available = new Set(permissions.value.map((permission) => permission.codigo))
  const presets = {
    read: ['VER_CASOS'],
    standard: [
      'VER_CASOS',
      'TOMAR_CASO',
      'PEDIR_ACLARACION',
      'REGISTRAR_GESTION',
      'SOLICITAR_INSCRIPCION',
      'PROPONER_ALTERNATIVA',
      'CERRAR',
      'VER_CONTEXTO_ACADEMICO',
    ],
    all: permissions.value.map((permission) => permission.codigo),
    clear: [],
  }
  selectedPermissions.value = (presets[preset] || []).filter((code) => available.has(code))
}

async function submitAccess() {
  if (!canSubmitAccess.value) return
  savingAccess.value = true
  error.value = ''
  const editing = accessMode.value === 'edit'
  const payload = { permisos: selectedPermissions.value }
  try {
    if (editing) {
      await api.put(`/coordinacion/delegaciones/${editingId.value}`, payload)
    } else {
      await api.post('/coordinacion/delegaciones', {
        ...payload,
        unidad_id: Number(selectedUnitId.value),
        asistente_id: Number(assistantId.value),
      })
    }
    resetAccessForm()
    await loadUnit()
    await showSuccessAlert(
      editing ? 'Acceso actualizado' : 'Colaborador añadido',
      editing
        ? 'Las potestades se actualizaron y la versión anterior quedó en el historial.'
        : 'La colaboración quedó habilitada para esta unidad.',
    )
  } catch (exception) {
    await showErrorAlert(
      'No se pudo guardar el acceso',
      exception instanceof Error ? exception.message : 'Intenta nuevamente.',
    )
  } finally {
    savingAccess.value = false
  }
}

function addCourseGroup() {
  courseGroups.value.push({
    key: nextCourseGroupId++,
    courseId: undefined,
    assignments: [{ key: nextAssignmentId++, responsibleId: '', percentage: 100 }],
  })
}

function removeCourseGroup(groupKey) {
  courseGroups.value = courseGroups.value.filter((group) => group.key !== groupKey)
}

function addResponsible(group) {
  const used = new Set(group.assignments.map((assignment) => assignment.responsibleId))
  const available = distribution.value.participants.find(
    (participant) => !used.has(String(participant.id)),
  )
  if (!available) return
  group.assignments.push({
    key: nextAssignmentId++,
    responsibleId: String(available.id),
    percentage: Math.max(0, 100 - courseGroupTotal(group)),
  })
}

function removeResponsible(group, assignmentKey) {
  group.assignments = group.assignments.filter(
    (assignment) => assignment.key !== assignmentKey,
  )
}

function completeWith(group, assignment) {
  assignment.percentage = Number(assignment.percentage || 0)
    + Math.max(0, 100 - courseGroupTotal(group))
}

function courseGroupTotal(group) {
  return group.assignments.reduce(
    (total, assignment) => total + Number(assignment.percentage || 0),
    0,
  )
}

function courseFor(courseId) {
  return distribution.value.courses.find(
    (course) => Number(course.id) === Number(courseId),
  )
}

function groupStatusText(group) {
  const total = courseGroupTotal(group)
  if (total === 100) return 'Suma: 100% · Válida'
  if (total < 100) return `Incompleta: ${total}% · falta ${100 - total}%`
  return `Excede: ${total}% · reduce ${total - 100}%`
}

function groupStatusClass(group) {
  const total = courseGroupTotal(group)
  if (total === 100) return 'is-valid'
  if (total < 100) return 'is-incomplete'
  return 'is-invalid'
}

function participantName(id) {
  return distribution.value.participants.find(
    (participant) => String(participant.id) === String(id),
  )?.nombre || 'Responsable actual'
}

function distributionPayload() {
  const rules = [
    ...distribution.value.participants
      .filter((participant) => Number(generalShares.value[participant.id] || 0) > 0)
      .map((participant) => ({
        responsable_id: participant.id,
        curso_id: null,
        porcentaje: Number(generalShares.value[participant.id]),
      })),
    ...courseGroups.value.flatMap((group) => group.assignments.map((assignment) => ({
      responsable_id: Number(assignment.responsibleId),
      curso_id: Number(group.courseId),
      porcentaje: Number(assignment.percentage),
    }))),
  ]
  return {
    reglas: rules,
    alcance_aplicacion: distributionScope.value,
    incluir_protegidas: distributionScope.value === 'REBALANCEAR_ABIERTAS'
      && includeProtectedCases.value,
    excluir_solicitud_ids: excludedCases.value.map((item) => item.id),
  }
}

async function previewDistribution() {
  if (!distributionValid.value) return
  previewingDistribution.value = true
  error.value = ''
  await nextTick()
  try {
    const response = await api.post(
      `/coordinacion/unidades/${Number(selectedUnitId.value)}/distribucion/previsualizacion`,
      distributionPayload(),
    )
    await nextTick()
    distributionPreview.value = response.data
  } catch (exception) {
    await showErrorAlert(
      'No se pudo revisar la distribución',
      exception instanceof Error ? exception.message : 'Intenta nuevamente.',
    )
  } finally {
    previewingDistribution.value = false
  }
}

async function excludeMovement(movement) {
  if (!excludedCases.value.some((item) => item.id === movement.solicitud_id)) {
    excludedCases.value.push({
      id: movement.solicitud_id,
      codigo: movement.codigo_publico,
      movement: { ...movement },
    })
  }
  await previewDistribution()
}

async function restoreExcluded(caseId) {
  excludedCases.value = excludedCases.value.filter((item) => item.id !== caseId)
  await previewDistribution()
}

async function saveDistribution() {
  if (!canSaveDistribution.value) return
  const confirmation = await showConfirmAlert(
    'Guardar y aplicar distribución',
    'Se guardarán las reglas y se aplicarán al alcance seleccionado. Revisa la vista previa antes de continuar.',
    'Guardar y aplicar',
  )
  if (!confirmation.isConfirmed) return
  savingDistribution.value = true
  error.value = ''
  try {
    const response = await api.put(
      `/coordinacion/unidades/${Number(selectedUnitId.value)}/distribucion`,
      distributionPayload(),
    )
    const plan = response.data.plan
    const applied = plan?.casos_reasignados || 0
    const considered = plan?.casos_considerados || 0
    const newOnly = distributionScope.value === 'SOLO_NUEVAS'
    await loadUnit()
    await showSuccessAlert(
      'Distribución guardada',
      newOnly
        ? 'El plan quedó activo para las solicitudes nuevas.'
        : `${applied} caso(s) cambiaron de responsable entre ${considered} considerado(s).`,
    )
  } catch (exception) {
    await showErrorAlert(
      'No se pudo guardar la distribución',
      exception instanceof Error ? exception.message : 'Intenta nuevamente.',
    )
  } finally {
    savingDistribution.value = false
  }
}

async function requestRevocation(delegation) {
  const response = await showTextInputConfirmAlert({
    title: `Revocar acceso de ${delegation.asistente.nombre}`,
    text: 'Sus casos abiertos quedarán sin responsable y conservarán el mismo estado. Si participa en el reparto automático, el plan se desactivará.',
    inputLabel: 'Motivo de revocación',
    confirmText: 'Revocar acceso',
    validationMessage: 'Escribe un motivo de al menos 3 caracteres.',
  })
  if (!response.isConfirmed) return
  await revoke(delegation, response.value)
}

async function revoke(delegation, reason) {
  revoking.value = true
  error.value = ''
  try {
    const response = await api.post(
      `/coordinacion/delegaciones/${delegation.id}/revocacion`,
      { motivo: reason.trim() },
    )
    const count = response.data.casos_desasignados
    const casesMessage = count === 1
      ? 'Un caso abierto quedó sin responsable.'
      : `${count} casos abiertos quedaron sin responsable.`
    const planMessage = response.data.plan_distribucion_desactivado
      ? ' El reparto automático se desactivó y debe configurarse nuevamente.'
      : ''
    resetAccessForm()
    await loadUnit()
    await showSuccessAlert('Acceso revocado', `${casesMessage}${planMessage}`)
  } catch (exception) {
    await showErrorAlert(
      'No se pudo revocar el acceso',
      exception instanceof Error ? exception.message : 'Intenta nuevamente.',
    )
  } finally {
    revoking.value = false
  }
}

function permissionName(code) {
  return permissions.value.find((item) => item.codigo === code)?.nombre || code
}

function participantGeneralShare(userId) {
  return Number(distribution.value.plan?.reglas.find(
    (rule) => rule.curso_id === null && rule.responsable_id === userId,
  )?.porcentaje || 0)
}

function participantCourses(userId) {
  return (distribution.value.plan?.reglas || [])
    .filter((rule) => rule.curso_id !== null && rule.responsable_id === userId)
    .map((rule) => (
      `${rule.curso?.codigo || courseFor(rule.curso_id)?.codigo || 'Materia'} (${rule.porcentaje}%)`
    ))
}

function scrollToDistribution() {
  distributionCard.value?.scrollIntoView({ behavior: 'smooth', block: 'start' })
}

function currentResponsibleName(item) {
  return item.responsable?.nombre || 'Sin responsable'
}
</script>

<template>
  <section class="team-view">
    <div class="d-flex flex-wrap align-items-end justify-content-between gap-3 mb-4">
      <div>
        <div class="d-flex flex-wrap align-items-center gap-2">
          <h1 class="h2 mb-0">Equipo de coordinación</h1>
          <button
            type="button"
            class="btn btn-link team-help-toggle p-0 text-decoration-none"
            :aria-expanded="transferGuideOpen"
            aria-controls="team-transfer-guide"
            @click="transferGuideOpen = !transferGuideOpen"
          >
            <i class="fa-regular fa-circle-question" aria-hidden="true" />
            Cómo transferir solicitudes
            <i
              class="fa-solid fa-chevron-down team-help-chevron"
              :class="{ 'is-open': transferGuideOpen }"
              aria-hidden="true"
            />
          </button>
        </div>
        <p class="text-body-secondary mb-0 mt-1">Accesos y reparto de solicitudes por unidad.</p>
      </div>
      <button
        v-if="units.length && !loading"
        type="button"
        class="btn btn-danger"
        @click="startCreate"
      >
        Añadir colaborador
      </button>
    </div>

    <div v-if="loading" class="d-flex align-items-center gap-2 py-4" role="status">
      <span class="spinner-border spinner-border-sm" aria-hidden="true" />
      Cargando equipo…
    </div>

    <template v-else>
      <div v-if="error" class="alert alert-danger" role="alert">{{ error }}</div>

      <div v-if="!units.length" class="alert alert-light border" role="status">
        No tienes unidades como coordinador titular para administrar delegaciones.
      </div>

      <template v-else>
        <section
          v-if="transferGuideOpen"
          id="team-transfer-guide"
          class="card team-guide-panel mb-4"
          aria-labelledby="team-transfer-guide-title"
        >
          <div class="card-body py-3">
            <h2 id="team-transfer-guide-title" class="h6 mb-2">Cómo transferir solicitudes</h2>
            <ol class="mb-2 ps-4">
              <li>Habilita aquí el acceso y las potestades de cada colaborador.</li>
              <li>Usa <strong>Aplicar el plan</strong> para distribuir solicitudes nuevas, sin responsable o abiertas.</li>
              <li>Para mover un solo caso, abre su detalle en la bandeja y usa <strong>Asignar o transferir este caso</strong>.</li>
            </ol>
            <p class="mb-0 small text-body-secondary">
              Un colaborador puede devolver su caso al coordinador titular desde las acciones del propio caso.
            </p>
          </div>
        </section>

        <section class="card shadow-sm mb-4">
          <div class="card-body">
            <label class="form-label" for="team-unit">Unidad académica</label>
            <select id="team-unit" v-model="selectedUnitId" class="form-select team-unit-select">
              <option v-for="unit in units" :key="unit.id" :value="String(unit.id)">
                {{ unit.codigo }} — {{ unit.nombre }}
              </option>
            </select>
          </div>
        </section>

        <section class="card shadow-sm mb-4">
          <div class="card-body">
            <div class="d-flex align-items-center justify-content-between gap-3 mb-3">
              <h2 class="h4 mb-0">Equipo</h2>
              <span class="small text-body-secondary">
                {{ teamMembers.length }} integrante{{ teamMembers.length === 1 ? '' : 's' }} activo{{ teamMembers.length === 1 ? '' : 's' }}
              </span>
            </div>
            <div v-if="!teamMembers.length" class="alert alert-light border mb-0">
              No hay integrantes activos en esta unidad.
            </div>
            <div v-else class="team-member-list">
              <article
                v-for="member in teamMembers"
                :key="member.key"
                class="team-member border rounded p-3"
              >
                <div class="team-member-layout">
                  <div class="team-member-content">
                    <h3 class="h6 mb-1">{{ member.user.nombre }}</h3>
                    <p class="small text-body-secondary mb-2">
                      {{ member.isOwner ? 'Coordinador titular' : member.user.email }}
                    </p>
                    <div class="member-permissions d-flex flex-wrap gap-2 mb-2">
                      <span
                        v-for="permission in member.permissions"
                        :key="permission"
                        class="badge text-bg-light border fw-semibold"
                      >
                        {{ permissionName(permission) }}
                      </span>
                    </div>
                    <button
                      type="button"
                      class="team-workload-link btn btn-link p-0 text-decoration-none small"
                      @click="scrollToDistribution"
                    >
                      <strong>Regla activa:</strong>
                      <template v-if="participantGeneralShare(member.user.id)">
                        {{ participantGeneralShare(member.user.id) }}% del resto de solicitudes
                      </template>
                      <template v-if="participantCourses(member.user.id).length">
                        <span v-if="participantGeneralShare(member.user.id)"> · </span>
                        {{ participantCourses(member.user.id).join(', ') }}
                      </template>
                      <span
                        v-if="!participantGeneralShare(member.user.id)
                          && !participantCourses(member.user.id).length"
                        class="text-body-secondary"
                      >
                        sin regla activa
                      </span>
                    </button>
                  </div>
                  <div v-if="!member.isOwner" class="team-member-actions d-flex align-items-start gap-2">
                    <button
                      type="button"
                      class="btn btn-outline-secondary btn-sm"
                      @click="startEdit(member.delegation)"
                    >
                      Editar acceso
                    </button>
                    <button
                      type="button"
                      class="btn btn-outline-danger btn-sm"
                      :disabled="revoking"
                      @click="requestRevocation(member.delegation)"
                    >
                      Revocar
                    </button>
                  </div>
                </div>
              </article>
            </div>
          </div>
        </section>

        <section id="team-distribution" ref="distributionCard" class="card shadow-sm mb-4 workload-card">
          <div class="card-body">
            <div class="d-flex flex-wrap align-items-start justify-content-between gap-2 mb-2">
              <div>
                <h2 class="h4 mb-1">Distribución</h2>
                <p class="text-body-secondary mb-0">
                  Las materias específicas tienen prioridad sobre el reparto general. Antes de guardar podrás revisar exactamente qué casos cambiarían de responsable.
                </p>
              </div>
              <span class="badge text-bg-light border text-body-secondary">
                {{ distribution.plan ? 'Plan activo' : 'Sin plan guardado' }}
              </span>
            </div>

            <h3 class="h6 mt-4">Reparto del resto</h3>
            <div class="workload-general-list mb-2">
              <label
                v-for="participant in distribution.participants"
                :key="participant.id"
                class="workload-person-row"
                :for="`share-${participant.id}`"
              >
                <span>
                  <strong>{{ participant.nombre }}</strong>
                  <small class="d-block text-body-secondary">
                    {{ participant.es_coordinador_titular ? 'Coordinador titular' : 'Colaborador' }}
                  </small>
                </span>
                <span class="input-group workload-percentage">
                  <input
                    :id="`share-${participant.id}`"
                    v-model.number="generalShares[participant.id]"
                    class="form-control"
                    type="number"
                    min="0"
                    max="100"
                  >
                  <span class="input-group-text">%</span>
                </span>
              </label>
            </div>
            <p class="small mb-4" :class="generalTotal === 100 ? 'text-success' : 'text-danger'">
              Total general: {{ generalTotal }}%
            </p>

            <div class="d-flex flex-wrap align-items-start justify-content-between gap-3 mb-3">
              <div>
                <h3 class="h6 mb-1">Materias específicas</h3>
                <p class="small text-body-secondary mb-0">
                  Cada materia añadida reemplaza el reparto general y debe sumar <strong>100%</strong> entre sus responsables.
                </p>
              </div>
              <button type="button" class="btn btn-outline-secondary btn-sm" @click="addCourseGroup">
                <i class="fa-solid fa-plus me-1" aria-hidden="true" /> Añadir materia
              </button>
            </div>

            <p v-if="!courseGroups.length" class="empty-specific-courses border rounded p-3 small text-body-secondary">
              Ninguna materia tiene un responsable diferente al reparto general.
            </p>
            <div v-else class="course-group-list mb-4">
              <section
                v-for="group in courseGroups"
                :key="group.key"
                class="course-rule-group border rounded"
                :class="groupStatusClass(group)"
              >
                <header class="course-rule-header">
                  <div class="course-rule-course">
                    <label class="form-label small fw-semibold" :for="`course-${group.key}`">
                      Materia
                    </label>
                    <CourseSearchSelect
                      :input-id="`course-${group.key}`"
                      v-model="group.courseId"
                      :courses="distribution.courses"
                      :excluded-course-ids="selectedCourseIds.filter((id) => id !== group.courseId)"
                      placeholder="Buscar por código o nombre"
                    />
                  </div>
                  <span class="course-rule-status" :class="groupStatusClass(group)">
                    {{ groupStatusText(group) }}
                  </span>
                  <button
                    type="button"
                    class="btn btn-outline-danger btn-sm"
                    @click="removeCourseGroup(group.key)"
                  >
                    Eliminar materia
                  </button>
                </header>

                <div class="course-assignment-list">
                  <div
                    v-for="assignment in group.assignments"
                    :key="assignment.key"
                    class="course-assignment-row"
                  >
                    <label class="visually-hidden" :for="`responsible-${assignment.key}`">
                      Responsable
                    </label>
                    <select
                      :id="`responsible-${assignment.key}`"
                      v-model="assignment.responsibleId"
                      class="form-select"
                      aria-label="Responsable de materia"
                    >
                      <option value="" disabled>Selecciona responsable</option>
                      <option
                        v-for="participant in distribution.participants"
                        :key="participant.id"
                        :value="String(participant.id)"
                        :disabled="group.assignments.some((item) => item !== assignment
                          && String(item.responsibleId) === String(participant.id))"
                      >
                        {{ participant.nombre }}
                      </option>
                    </select>
                    <span class="input-group workload-percentage">
                      <input
                        v-model.number="assignment.percentage"
                        class="form-control"
                        type="number"
                        min="1"
                        max="100"
                        aria-label="Porcentaje de materia"
                      >
                      <span class="input-group-text">%</span>
                    </span>
                    <button
                      v-if="group.assignments.length > 1"
                      type="button"
                      class="btn btn-link text-danger p-0 text-decoration-none"
                      aria-label="Quitar responsable"
                      @click="removeResponsible(group, assignment.key)"
                    >
                      Quitar
                    </button>
                  </div>
                </div>

                <div v-if="courseGroupTotal(group) < 100" class="course-rule-assist">
                  <span class="small">
                    Faltan <strong>{{ 100 - courseGroupTotal(group) }}%</strong> para completar esta materia.
                  </span>
                  <div class="d-flex flex-wrap gap-2">
                    <button
                      v-if="group.assignments.length < distribution.participants.length"
                      type="button"
                      class="btn btn-outline-secondary btn-sm"
                      @click="addResponsible(group)"
                    >
                      <i class="fa-solid fa-plus me-1" aria-hidden="true" /> Añadir responsable
                    </button>
                    <button
                      v-if="group.assignments[0]?.responsibleId"
                      type="button"
                      class="btn btn-outline-secondary btn-sm"
                      @click="completeWith(group, group.assignments[0])"
                    >
                      Completar al 100% con {{ participantName(group.assignments[0].responsibleId) }}
                    </button>
                  </div>
                </div>
              </section>
            </div>

            <fieldset class="border rounded p-3 mb-3">
              <legend class="h6 float-none w-auto px-1">Aplicar el plan</legend>
              <div class="d-grid gap-2">
                <label class="form-check">
                  <input
                    v-model="distributionScope"
                    class="form-check-input"
                    type="radio"
                    value="SOLO_NUEVAS"
                  >
                  <span class="form-check-label">
                    <strong>Solo solicitudes nuevas</strong>
                    <small class="d-block text-body-secondary">No modifica ningún caso que ya existe.</small>
                  </span>
                </label>
                <label class="form-check">
                  <input
                    v-model="distributionScope"
                    class="form-check-input"
                    type="radio"
                    value="SIN_ASIGNAR"
                  >
                  <span class="form-check-label">
                    <strong>Asignar también las existentes sin responsable</strong>
                    <small class="d-block text-body-secondary">Conserva todas las asignaciones que ya tienen responsable.</small>
                  </span>
                </label>
                <label class="form-check">
                  <input
                    v-model="distributionScope"
                    class="form-check-input"
                    type="radio"
                    value="REBALANCEAR_ABIERTAS"
                  >
                  <span class="form-check-label">
                    <strong>Rebalancear todos los casos abiertos</strong>
                    <small class="d-block text-body-secondary">Minimiza movimientos y nunca incluye casos cerrados o cancelados.</small>
                  </span>
                </label>
              </div>

              <label
                v-if="distributionScope === 'REBALANCEAR_ABIERTAS'"
                class="form-check border-top mt-3 pt-3"
              >
                <input
                  v-model="includeProtectedCases"
                  class="form-check-input"
                  type="checkbox"
                >
                <span class="form-check-label">
                  <strong>Incluir casos protegidos por una asignación o devolución manual</strong>
                  <small class="d-block text-body-secondary">
                    Por defecto, estos casos no se mueven durante el rebalanceo.
                  </small>
                </span>
              </label>
            </fieldset>

            <div class="distribution-actions d-flex flex-wrap align-items-center gap-2 mb-3">
              <button
                type="button"
                class="btn btn-outline-secondary"
                :disabled="!distributionValid || previewingDistribution"
                @click="previewDistribution"
              >
                {{ previewingDistribution ? 'Calculando…' : 'Revisar distribución' }}
              </button>
              <button
                type="button"
                class="btn btn-danger"
                :disabled="!canSaveDistribution"
                @click="saveDistribution"
              >
                {{ savingDistribution ? 'Guardando…' : 'Guardar y aplicar' }}
              </button>
              <span v-if="distributionActionHint" class="small text-body-secondary">
                {{ distributionActionHint }}
              </span>
            </div>

            <section
              v-if="distributionPreview"
              class="distribution-preview border rounded p-3"
              aria-live="polite"
            >
              <div class="d-flex flex-wrap align-items-start justify-content-between gap-3 mb-3">
                <div>
                  <div class="d-flex flex-wrap align-items-center gap-2">
                    <h3 class="h5 mb-0">Vista previa de cambios</h3>
                    <span class="badge text-bg-light border">{{ previewChangeCount }} movimientos</span>
                  </div>
                  <p class="small text-body-secondary mb-0 mt-1">
                    Solo se muestran los casos que cambiarán de responsable; los {{ previewNoChangeCount }} restantes mantienen su asignación actual.
                  </p>
                </div>
                <label class="form-check form-switch mb-0">
                  <input v-model="showUnchanged" class="form-check-input" type="checkbox">
                  <span class="form-check-label small">
                    Mostrar también los {{ previewNoChangeCount }} sin cambio
                  </span>
                </label>
              </div>

              <div class="preview-kpi-grid mb-3">
                <div class="preview-kpi">
                  <span>Casos abiertos</span>
                  <strong>{{ distributionPreview.casos_abiertos }}</strong>
                </div>
                <div class="preview-kpi">
                  <span>Considerados</span>
                  <strong>{{ previewConsideredCount }}</strong>
                </div>
                <div class="preview-kpi">
                  <span>Cambios</span>
                  <strong>{{ previewChangeCount }}</strong>
                </div>
                <div class="preview-kpi">
                  <span>Sin cambio</span>
                  <strong>{{ previewNoChangeCount }}</strong>
                </div>
              </div>

              <section class="projected-load border rounded p-3 mb-3">
                <div class="d-flex flex-wrap justify-content-between gap-2 mb-2">
                  <strong class="small">Resultado final estimado de la bandeja</strong>
                  <div class="projected-load-legend d-flex flex-wrap gap-3">
                    <span v-for="load in projectedLoads" :key="load.id" class="small">
                      <i :class="`projected-dot tone-${load.tone}`" aria-hidden="true" />
                      <strong>{{ load.name }}:</strong> {{ load.count }} casos ({{ load.percent }}%)
                    </span>
                  </div>
                </div>
                <div class="projected-load-bar" role="img" aria-label="Distribución final estimada">
                  <span
                    v-for="load in projectedLoads"
                    :key="load.id"
                    class="projected-load-segment"
                    :class="`tone-${load.tone}`"
                    :style="{ width: `${load.percent}%` }"
                    :title="`${load.name}: ${load.count} (${load.percent}%)`"
                  />
                </div>
              </section>

              <p
                v-if="distributionPreview.casos_protegidos_omitidos"
                class="small text-body-secondary border-start ps-2"
              >
                {{ distributionPreview.casos_protegidos_omitidos }} caso(s) protegido(s) quedaron fuera.
              </p>
              <p v-if="!previewRows.length" class="mb-0 text-body-secondary">
                Guardar este alcance no cambiará responsables de casos existentes.
              </p>
              <div v-else class="table-responsive distribution-preview-table">
                <table class="table table-sm align-middle mb-0">
                  <thead>
                    <tr>
                      <th>Caso</th>
                      <th>Materia</th>
                      <th>Origen actual</th>
                      <th>Cambio propuesto</th>
                      <th class="text-end">Decisión</th>
                    </tr>
                  </thead>
                  <tbody>
                    <tr
                      v-for="row in previewRows"
                      :key="row.key"
                      :class="{ 'preview-row-muted': row.kind !== 'movement' }"
                    >
                      <template v-if="row.kind === 'unchanged'">
                        <td><strong>{{ row.item.codigo_publico }}</strong></td>
                        <td>{{ row.item.curso.codigo }}</td>
                        <td>{{ currentResponsibleName(row.item) }}</td>
                        <td>Sin cambio</td>
                        <td />
                      </template>
                      <template v-else>
                        <td>
                          <strong>{{ row.movement.codigo_publico }}</strong>
                          <span v-if="row.movement.protegida" class="badge text-bg-light border ms-1">
                            Protegido
                          </span>
                        </td>
                        <td>{{ row.movement.curso_codigo }}</td>
                        <td>{{ row.movement.responsable_actual_nombre || 'Sin responsable' }}</td>
                        <td>
                          <template v-if="row.kind === 'excluded'">Sin cambio · excluido</template>
                          <template v-else>{{ row.movement.responsable_propuesto_nombre }}</template>
                        </td>
                        <td class="text-end">
                          <button
                            type="button"
                            class="btn btn-outline-secondary btn-sm"
                            :disabled="previewingDistribution"
                            @click="row.kind === 'excluded'
                              ? restoreExcluded(row.movement.solicitud_id)
                              : excludeMovement(row.movement)"
                          >
                            {{ row.kind === 'excluded' ? 'Incluir' : 'Excluir' }}
                          </button>
                        </td>
                      </template>
                    </tr>
                  </tbody>
                </table>
              </div>
            </section>
          </div>
        </section>

        <details v-if="historicalDelegations.length" class="card shadow-sm">
          <summary class="card-header fw-semibold">
            Historial de accesos ({{ historicalDelegations.length }})
          </summary>
          <div class="card-body">
            <ol class="mb-0">
              <li v-for="delegation in historicalDelegations" :key="delegation.id" class="mb-3">
                <strong>{{ delegation.asistente.nombre }}</strong>
                <span class="d-block small text-body-secondary">
                  Otorgada {{ new Date(delegation.otorgada_en).toLocaleString() }} ·
                  Revocada {{ new Date(delegation.revocada_en).toLocaleString() }}
                </span>
                <span class="d-block">{{ delegation.motivo_revocacion }}</span>
              </li>
            </ol>
          </div>
        </details>
      </template>
    </template>

    <div
      v-if="accessMode"
      class="modal d-block team-access-modal"
      tabindex="-1"
      role="dialog"
      aria-modal="true"
      aria-labelledby="team-access-title"
      @click.self="resetAccessForm"
    >
      <div class="modal-dialog modal-xl modal-dialog-centered modal-dialog-scrollable">
        <div
          class="modal-content team-access-form"
          :class="accessMode === 'edit' ? 'team-access-edit' : 'team-access-create'"
        >
          <div class="modal-header align-items-start">
            <div>
              <h2 id="team-access-title" class="modal-title h4 mb-1">
                {{ accessMode === 'edit'
                  ? `Editar acceso — ${editingDelegation?.asistente.nombre || ''}`
                  : 'Añadir colaborador' }}
              </h2>
              <p class="small text-body-secondary mb-0">
                Define qué operaciones podrá realizar esta persona en la unidad seleccionada.
              </p>
            </div>
          </div>

          <form id="team-access-form" @submit.prevent="submitAccess">
            <div class="modal-body">
              <div v-if="accessMode === 'create'" class="mb-4">
                <label class="form-label" for="team-assistant">Persona</label>
                <select id="team-assistant" v-model="assistantId" class="form-select" required>
                  <option value="" disabled>Selecciona una cuenta existente</option>
                  <option
                    v-for="candidate in availableCandidates"
                    :key="candidate.id"
                    :value="String(candidate.id)"
                  >
                    {{ candidate.nombre }} — {{ candidate.email }}
                  </option>
                </select>
              </div>
              <div v-else class="edited-person border rounded mb-4">
                <strong>{{ editingDelegation?.asistente.nombre }}</strong>
                <span>{{ editingDelegation?.asistente.email }}</span>
              </div>

              <fieldset>
                <div class="d-flex flex-wrap align-items-center justify-content-between gap-3 mb-3">
                  <legend class="h6 mb-0 w-auto">
                    Potestades
                    <span class="fw-normal text-body-secondary">
                      ({{ selectedPermissions.length }} de {{ permissions.length }} seleccionadas)
                    </span>
                  </legend>
                  <div class="permission-presets d-flex flex-wrap align-items-center gap-2">
                    <span class="small text-body-secondary">Atajos:</span>
                    <button type="button" class="btn btn-outline-secondary btn-sm" @click="applyPermissionPreset('read')">Solo lectura</button>
                    <button type="button" class="btn btn-outline-secondary btn-sm" @click="applyPermissionPreset('standard')">Gestión estándar</button>
                    <button type="button" class="btn btn-outline-secondary btn-sm" @click="applyPermissionPreset('all')">Acceso total</button>
                    <button type="button" class="btn btn-outline-secondary btn-sm" @click="applyPermissionPreset('clear')">Limpiar</button>
                  </div>
                </div>
                <div class="permission-grid">
                  <label
                    v-for="permission in permissions"
                    :key="permission.codigo"
                    class="permission-option border rounded p-3"
                  >
                    <span class="d-flex gap-2 align-items-start">
                      <input
                        v-model="selectedPermissions"
                        class="form-check-input mt-1"
                        type="checkbox"
                        :value="permission.codigo"
                        :disabled="permission.codigo === 'VER_CASOS' && hasOperationalPermission"
                      >
                      <span>
                        <strong>{{ permission.nombre }}</strong>
                        <small
                          v-if="permission.codigo === 'VER_CASOS'"
                          class="badge text-bg-light border ms-1"
                        >
                          Base
                        </small>
                        <small class="d-block text-body-secondary mt-1">{{ permission.descripcion }}</small>
                      </span>
                    </span>
                  </label>
                </div>
              </fieldset>
            </div>

            <div class="modal-footer justify-content-between">
              <p class="small text-body-secondary mb-0 me-auto">
                «Ver casos» se mantiene activa automáticamente si hay acciones operativas.
              </p>
              <button
                type="button"
                class="btn btn-outline-secondary team-access-cancel"
                :disabled="savingAccess"
                @click="resetAccessForm"
              >
                Cancelar
              </button>
              <button
                type="submit"
                class="btn btn-danger team-access-save"
                :disabled="!canSubmitAccess"
              >
                {{ savingAccess
                  ? 'Guardando…'
                  : accessMode === 'edit' ? 'Guardar cambios' : 'Añadir al equipo' }}
              </button>
            </div>
          </form>
        </div>
      </div>
    </div>
    <div v-if="accessMode" class="modal-backdrop fade show" />
  </section>
</template>
