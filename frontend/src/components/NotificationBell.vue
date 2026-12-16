<script setup>
import { onMounted, ref } from 'vue'
import { storeToRefs } from 'pinia'
import { useNotificationsStore } from '../stores/notifications'

const notifications = useNotificationsStore()
const { items, unreadCount, loading, error } = storeToRefs(notifications)
const open = ref(false)

function formattedDate(value) {
  return new Intl.DateTimeFormat('es-EC', {
    dateStyle: 'short',
    timeStyle: 'short',
  }).format(new Date(value))
}

async function openNotification(notification) {
  open.value = false
  try {
    await notifications.markRead(notification)
  } catch {
    // El enlace al caso sigue funcionando aunque falle la marca de lectura.
  }
}

onMounted(() => notifications.load())
</script>

<template>
  <div class="notification-menu">
    <button
      class="btn btn-link nav-link notification-trigger px-2"
      type="button"
      aria-label="Notificaciones"
      :aria-expanded="open"
      @click="open = !open"
    >
      <i class="fa-regular fa-bell" aria-hidden="true"></i>
      <span v-if="unreadCount" class="notification-badge">
        {{ unreadCount > 99 ? '99+' : unreadCount }}
      </span>
    </button>

    <section v-if="open" class="notification-panel card shadow" aria-label="Notificaciones">
      <div class="card-header d-flex align-items-center justify-content-between gap-3">
        <strong>Notificaciones</strong>
        <button
          class="btn btn-sm btn-outline-secondary"
          type="button"
          :disabled="loading"
          @click="notifications.load()"
        >
          Actualizar
        </button>
      </div>

      <div v-if="loading && !items.length" class="p-3 text-body-secondary">
        Cargando…
      </div>
      <div v-else-if="error && !items.length" class="p-3 text-danger" role="alert">
        {{ error }}
      </div>
      <div v-else-if="!items.length" class="p-3 text-body-secondary">
        No tienes notificaciones.
      </div>
      <div v-else class="list-group list-group-flush notification-list">
        <RouterLink
          v-for="notification in items"
          :key="notification.id"
          class="list-group-item list-group-item-action notification-item"
          :class="{ 'notification-unread': !notification.leida_en }"
          :to="`/solicitudes/${notification.solicitud_id}`"
          @click="openNotification(notification)"
        >
          <span class="d-flex align-items-start justify-content-between gap-2">
            <strong>{{ notification.titulo }}</strong>
            <span v-if="!notification.leida_en" class="notification-dot" aria-label="No leída"></span>
          </span>
          <span class="d-block small mt-1">{{ notification.mensaje }}</span>
          <span class="d-block text-body-secondary notification-date mt-1">
            {{ formattedDate(notification.creado_en) }}
          </span>
        </RouterLink>
      </div>
    </section>
  </div>
</template>
