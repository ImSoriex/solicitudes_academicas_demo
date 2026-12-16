<script setup>
import { storeToRefs } from 'pinia'
import { useRouter } from 'vue-router'
import NotificationBell from './components/NotificationBell.vue'
import { useSessionStore } from './stores/session'

const router = useRouter()
const session = useSessionStore()
const { user } = storeToRefs(session)

async function logout() {
  await session.logout()
  router.push('/login')
}
</script>

<template>
  <header class="navbar navbar-dark bg-danger shadow-sm">
    <div class="container-fluid app-shell d-flex flex-wrap gap-3">
      <div class="navbar-brand mb-0">
        <strong class="d-block">Solicitudes académicas</strong>
        <small class="d-block opacity-75">Entorno local con datos ficticios</small>
      </div>

      <nav v-if="user" class="d-flex flex-wrap align-items-center gap-1 ms-auto">
        <RouterLink
          v-if="user.es_estudiante"
          class="nav-link px-2"
          to="/solicitudes"
        >
          Mis solicitudes
        </RouterLink>
        <RouterLink
          v-if="user.puede_acceder_coordinacion"
          class="nav-link px-2"
          to="/coordinacion"
        >
          Bandeja
        </RouterLink>
        <RouterLink
          v-if="user.es_coordinador"
          class="nav-link px-2"
          to="/coordinacion/equipo"
        >
          Equipo
        </RouterLink>
        <NotificationBell />
        <button class="btn btn-link nav-link px-2" @click="logout">
          Cerrar sesión
        </button>
      </nav>
    </div>
  </header>

  <main class="container-fluid app-shell app-main">
    <RouterView />
  </main>
</template>
