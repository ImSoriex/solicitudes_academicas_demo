<script setup>
import CaseDetailPanel from '../cases/CaseDetailPanel.vue'
import CoordinatorCaseList from './CoordinatorCaseList.vue'

defineProps({
  error: {
    type: String,
    default: '',
  },
  items: {
    type: Array,
    required: true,
  },
  loading: {
    type: Boolean,
    default: false,
  },
  selectedId: {
    type: Number,
    default: undefined,
  },
})

const emit = defineEmits(['back-to-list', 'case-updated', 'select'])
</script>

<template>
  <div class="coordinator-split" :class="{ 'detail-open': selectedId }">
    <aside class="coordinator-list-pane card shadow-sm">
      <CoordinatorCaseList
        :error="error"
        :items="items"
        :loading="loading"
        :selected-id="selectedId"
        @select="emit('select', $event)"
      />
    </aside>

    <section class="coordinator-detail-pane card shadow-sm">
      <div class="card-body">
        <CaseDetailPanel
          v-if="selectedId"
          :case-id="selectedId"
          display-mode="split"
          is-coordinator
          show-mobile-back
          @back="emit('back-to-list')"
          @updated="emit('case-updated', $event)"
        />
        <div v-else class="empty-detail-state text-body-secondary" role="status">
          Selecciona un caso de la lista para consultar su detalle.
        </div>
      </div>
    </section>
  </div>
</template>
