import { defineStore } from 'pinia'
import { api } from '../api'
import { useNotificationsStore } from './notifications'

export const useRequestsStore = defineStore('requests', {
  state: () => ({
    current: null,
    alternatives: [],
    events: [],
    ownItems: [],
    coordinatorItems: [],
    coordinatorPagination: {
      page: 1,
      page_size: 25,
      total: 0,
      pages: 0,
    },
  }),

  actions: {
    async loadOwn() {
      this.ownItems = []
      const response = await api.get('/solicitudes')
      this.ownItems = response.data
    },

    async loadCoordinatorInbox(params = {}) {
      const response = await api.get('/coordinacion/solicitudes', { params })
      this.coordinatorItems = response.data.items
      this.coordinatorPagination = {
        page: response.data.page,
        page_size: response.data.page_size,
        total: response.data.total,
        pages: response.data.pages,
      }
      return response.data
    },

    async loadCase(id, isCoordinator) {
      this.current = null
      this.alternatives = []
      this.events = []
      const detailPath = isCoordinator
        ? `/coordinacion/solicitudes/${id}`
        : `/solicitudes/${id}`

      const academicContext = isCoordinator
        ? api
          .get(`/coordinacion/solicitudes/${id}/contexto-academico`)
          .then((response) => response.data)
          .catch((error) => (
            error?.status === 404
              ? null
              : {
                load_error: error instanceof Error
                  ? error.message
                  : 'No se pudo cargar el contexto académico',
              }
          ))
        : Promise.resolve(null)

      const [requestCase, events, context, alternatives] = await Promise.all([
        api.get(detailPath),
        api.get(`/solicitudes/${id}/eventos`),
        academicContext,
        api.get(`/solicitudes/${id}/alternativas`),
      ])

      this.current = requestCase.data
      this.events = events.data
      this.alternatives = alternatives.data
      if (isCoordinator) {
        try {
          await api.post(`/notificaciones/solicitudes/${id}/lectura`)
          const inboxItem = this.coordinatorItems.find((item) => item.id === Number(id))
          if (inboxItem) inboxItem.novedad = null
          requestCase.data.novedad = null
          await useNotificationsStore().load()
        } catch {
          // La lectura es auxiliar: el detalle del caso sigue siendo utilizable.
        }
      }
      return {
        item: requestCase.data,
        events: events.data,
        academicContext: context,
        alternatives: alternatives.data,
      }
    },

    async create(payload) {
      const response = await api.post('/solicitudes', payload)
      return response.data
    },

    async performAction(id, action, payload) {
      const endpoints = {
        TOMAR: 'tomar',
        PEDIR_ACLARACION: 'aclaraciones',
        RESPONDER_ACLARACION: 'respuestas',
        REGISTRAR_GESTION: 'gestiones',
        ESPERA_INSCRIPCION: 'espera-inscripcion',
        REPORTAR_INSCRIPCION_LOGRADA: 'resultado-inscripcion',
        REPORTAR_PROBLEMA_INSCRIPCION: 'resultado-inscripcion',
        CERRAR: 'cierre',
        REABRIR: 'reapertura',
        CANCELAR: 'cancelacion',
        DEVOLVER_COORDINACION: 'devolucion-coordinacion',
      }
      const endpoint = endpoints[action]
      if (!endpoint) {
        throw new Error('Acción no reconocida')
      }
      const response = await api.post(`/solicitudes/${id}/${endpoint}`, payload)
      return response.data
    },

    async loadEligibleAssignees(id) {
      const response = await api.get(
        `/coordinacion/solicitudes/${id}/responsables-elegibles`,
      )
      return response.data
    },

    async assignCase(id, payload) {
      const response = await api.post(`/solicitudes/${id}/asignacion`, payload)
      return response.data
    },

    async previewAlternative(id, payload) {
      const response = await api.post(
        `/solicitudes/${id}/alternativas/previsualizacion`,
        payload,
      )
      return response.data
    },

    async publishAlternative(id, payload) {
      const response = await api.post(`/solicitudes/${id}/alternativas`, payload)
      return response.data
    },

    async answerAlternative(id, payload) {
      const response = await api.post(`/alternativas/${id}/respuesta`, payload)
      return response.data
    },

    async withdrawAlternative(id, payload) {
      const response = await api.post(`/alternativas/${id}/retiro`, payload)
      return response.data
    },
  },
})
