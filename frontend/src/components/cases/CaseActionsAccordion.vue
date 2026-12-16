<script setup>
import { actionLabels } from '../../caseLabels'

const props = defineProps({
  actions: {
    type: Array,
    default: () => [],
  },
  activeAction: {
    type: String,
    default: '',
  },
  collapsed: {
    type: Boolean,
    default: false,
  },
  isTerminal: {
    type: Boolean,
    default: false,
  },
})

const emit = defineEmits(['select', 'update:collapsed'])

function syncCollapsed(event) {
  emit('update:collapsed', !event.currentTarget.open)
}
</script>

<template>
  <details
    class="card shadow-sm case-actions-card"
    :open="!props.collapsed"
    @toggle="syncCollapsed"
  >
    <summary class="card-header fw-semibold">Acciones</summary>
    <div class="card-body">
      <div v-if="!props.isTerminal && props.actions.length" class="d-flex flex-wrap gap-2">
        <button
          v-for="action in props.actions"
          :key="action"
          type="button"
          class="btn btn-sm"
          :class="props.activeAction === action ? 'btn-danger' : 'btn-outline-primary'"
          @click="emit('select', action)"
        >
          {{ actionLabels[action] }}
        </button>
      </div>
      <p v-else class="small text-body-secondary mb-0">
        {{ props.isTerminal ? 'Este caso está en modo de solo lectura.' : 'No hay acciones disponibles.' }}
      </p>
    </div>
  </details>
</template>
