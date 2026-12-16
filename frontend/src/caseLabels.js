export const actionLabels = {
  TOMAR: 'Tomar caso',
  PEDIR_ACLARACION: 'Pedir aclaración',
  RESPONDER_ACLARACION: 'Responder aclaración',
  REGISTRAR_GESTION: 'Registrar gestión',
  ESPERA_INSCRIPCION: 'Indicar intento de inscripción',
  REPORTAR_INSCRIPCION_LOGRADA: 'Logré inscribirme',
  REPORTAR_PROBLEMA_INSCRIPCION: 'Sigo teniendo el problema',
  CERRAR: 'Cerrar caso',
  REABRIR: 'Reabrir caso',
  CANCELAR: 'Cancelar solicitud',
  PROPONER_ALTERNATIVA: 'Proponer alternativa',
  DEVOLVER_COORDINACION: 'Devolver a coordinación',
}

export const actionDetailLabels = {
  PEDIR_ACLARACION: 'Comentario visible para el estudiante',
  RESPONDER_ACLARACION: 'Respuesta para coordinación',
  REGISTRAR_GESTION: 'Nota interna de coordinación',
  ESPERA_INSCRIPCION: 'Comentario visible para el estudiante',
  REPORTAR_INSCRIPCION_LOGRADA: 'Observación (opcional)',
  REPORTAR_PROBLEMA_INSCRIPCION: '¿Qué problema continúa?',
  CERRAR: 'Detalle del resultado',
  REABRIR: 'Justificación',
  CANCELAR: 'Motivo de cancelación',
  DEVOLVER_COORDINACION: 'Motivo de la devolución',
}

export const pendingLabels = {
  COORDINACION_REVISAR: 'Coordinación debe revisar',
  ESTUDIANTE_ACLARAR: 'Esperando al estudiante',
  COORDINACION_GESTIONAR: 'Coordinación debe gestionar',
  ESTUDIANTE_INSCRIBIR: 'Esperando intento de inscripción',
  ESTUDIANTE_RESPONDER_ALTERNATIVA: 'Esperando respuesta a la alternativa',
}

export const stateFilters = [
  ['', 'Todas'],
  ['RECIBIDA', 'Recibidas'],
  ['EN_REVISION', 'En revisión'],
  ['ESPERA_ESTUDIANTE', 'Espera estudiante'],
  ['ESPERA_GESTION', 'Espera gestión'],
  ['ESPERA_INSCRIPCION', 'Espera inscripción'],
  ['CERRADA', 'Cerradas'],
  ['CANCELADA', 'Canceladas'],
]

export const resultOptions = [
  ['MATERIA_SOLICITADA', 'Inscripción en la materia solicitada'],
  ['OTRA_MATERIA', 'Inscripción en otra materia'],
  ['NO_RESUELTA', 'No resuelta'],
  ['DESCONOCIDO', 'Resultado desconocido'],
  ['DESISTIMIENTO', 'Desistimiento'],
]

export const sourceOptions = [
  ['ESTUDIANTE', 'Declaración del estudiante'],
  ['COORDINADOR_MANUAL', 'Verificación manual de coordinación'],
  ['SIN_CONFIRMACION', 'Sin confirmación'],
]

export function humanize(value) {
  return value?.replaceAll('_', ' ') || ''
}

export function stateBadgeClass(state) {
  if (state === 'CERRADA') return 'text-bg-success'
  if (state === 'CANCELADA') return 'text-bg-danger'
  if (state?.startsWith('ESPERA_')) return 'text-bg-warning'
  if (state === 'EN_REVISION') return 'text-bg-dark'
  return 'text-bg-secondary'
}
