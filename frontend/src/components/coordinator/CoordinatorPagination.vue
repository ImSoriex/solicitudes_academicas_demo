<script setup>
import { computed } from 'vue'

const props = defineProps({
  loading: {
    type: Boolean,
    default: false,
  },
  page: {
    type: Number,
    required: true,
  },
  pageSize: {
    type: Number,
    required: true,
  },
  pages: {
    type: Number,
    required: true,
  },
  total: {
    type: Number,
    required: true,
  },
})

const emit = defineEmits(['update:page', 'update:pageSize'])

const visiblePages = computed(() => {
  if (props.pages <= 5) {
    return Array.from({ length: props.pages }, (_, index) => index + 1)
  }
  const start = Math.max(1, Math.min(props.page - 2, props.pages - 4))
  return Array.from({ length: 5 }, (_, index) => start + index)
})
</script>

<template>
  <div class="d-flex flex-wrap align-items-center justify-content-between gap-3">
    <div class="d-flex align-items-center gap-2">
      <span class="text-body-secondary">
        {{ total }} {{ total === 1 ? 'resultado' : 'resultados' }}
      </span>
      <label class="d-flex align-items-center gap-2 mb-0">
        <span class="visually-hidden">Resultados por página</span>
        <select
          :value="pageSize"
          class="form-select form-select-sm coordinator-page-size"
          :disabled="loading"
          aria-label="Resultados por página"
          @change="emit('update:pageSize', Number($event.target.value))"
        >
          <option :value="10">10 por página</option>
          <option :value="25">25 por página</option>
          <option :value="50">50 por página</option>
          <option :value="100">100 por página</option>
        </select>
      </label>
    </div>

    <nav v-if="pages > 1" aria-label="Paginación de solicitudes">
      <ul class="pagination pagination-sm mb-0">
        <li class="page-item" :class="{ disabled: page <= 1 || loading }">
          <button
            type="button"
            class="page-link"
            :disabled="page <= 1 || loading"
            aria-label="Página anterior"
            @click="emit('update:page', page - 1)"
          >
            Anterior
          </button>
        </li>
        <li
          v-for="pageNumber in visiblePages"
          :key="pageNumber"
          class="page-item"
          :class="{ active: pageNumber === page }"
        >
          <button
            type="button"
            class="page-link"
            :disabled="loading"
            :aria-current="pageNumber === page ? 'page' : undefined"
            @click="emit('update:page', pageNumber)"
          >
            {{ pageNumber }}
          </button>
        </li>
        <li class="page-item" :class="{ disabled: page >= pages || loading }">
          <button
            type="button"
            class="page-link"
            :disabled="page >= pages || loading"
            aria-label="Página siguiente"
            @click="emit('update:page', page + 1)"
          >
            Siguiente
          </button>
        </li>
      </ul>
    </nav>
  </div>
</template>
