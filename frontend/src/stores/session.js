import { defineStore } from 'pinia'
import { api } from '../api'

let restorePromise = null

export const useSessionStore = defineStore('session', {
  state: () => ({
    initialized: false,
    user: null,
  }),

  getters: {
    homePath: (state) => {
      if (state.user?.puede_acceder_coordinacion) return '/coordinacion'
      if (state.user?.puede_ver_dashboard_global) return '/analitica'
      return '/solicitudes'
    },
  },

  actions: {
    async restore() {
      if (this.initialized) {
        return this.user
      }
      if (restorePromise) {
        return restorePromise
      }

      restorePromise = api
        .get('/auth/me')
        .then((response) => {
          this.user = response.data
          return this.user
        })
        .catch(() => {
          this.user = null
          return null
        })
        .finally(() => {
          this.initialized = true
          restorePromise = null
        })

      return restorePromise
    },

    async login(credentials) {
      const response = await api.post('/auth/login', credentials)
      this.user = response.data
      this.initialized = true
      return this.user
    },

    async logout() {
      await api.post('/auth/logout')
      this.user = null
      this.initialized = true
    },
  },
})
