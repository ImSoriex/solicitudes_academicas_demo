<script setup>
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import { useSessionStore } from '../stores/session'

const email = ref('')
const password = ref('')
const error = ref('')
const router = useRouter()
const session = useSessionStore()

async function submit() {
  error.value = ''

  try {
    await session.login({
      email: email.value,
      password: password.value,
    })
    router.push(session.homePath)
  } catch (exception) {
    error.value = exception instanceof Error
      ? exception.message
      : 'No se pudo iniciar sesión'
  }
}
</script>

<template>
  <section class="card shadow-sm narrow-card">
    <div class="card-body p-4">
      <h1 class="h3">Iniciar sesión</h1>
      <p class="text-body-secondary">
        Ingresa con las credenciales proporcionadas para esta sesión.
      </p>

      <form class="d-grid gap-3" @submit.prevent="submit">
        <label class="form-label mb-0">
          Correo
          <input
            v-model="email"
            class="form-control mt-1"
            type="email"
            autocomplete="username"
            required
          />
        </label>

        <label class="form-label mb-0">
          Contraseña
          <input
            v-model="password"
            class="form-control mt-1"
            type="password"
            autocomplete="current-password"
            required
          />
        </label>

        <div v-if="error" class="alert alert-danger mb-0" role="alert">
          {{ error }}
        </div>
        <button type="submit" class="btn btn-primary">Ingresar</button>
      </form>
    </div>
  </section>
</template>
