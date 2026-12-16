import { defineStore } from 'pinia'
import { api } from '../api'

export const useNotificationsStore = defineStore('notifications', {
  state: () => ({
    items: [],
    unreadCount: 0,
    loading: false,
    error: '',
  }),

  actions: {
    async load() {
      this.loading = true
      this.error = ''
      try {
        const response = await api.get('/notificaciones', {
          params: { limite: 30 },
        })
        this.items = response.data.items
        this.unreadCount = response.data.no_leidas
      } catch (error) {
        this.error = error instanceof Error
          ? error.message
          : 'No se pudieron cargar las notificaciones'
      } finally {
        this.loading = false
      }
    },

    async markRead(notification) {
      if (notification.leida_en) {
        return notification
      }
      const response = await api.post(`/notificaciones/${notification.id}/lectura`)
      const index = this.items.findIndex((item) => item.id === notification.id)
      if (index !== -1) {
        this.items[index] = response.data
      }
      this.unreadCount = Math.max(0, this.unreadCount - 1)
      return response.data
    },
  },
})
