<script setup>
import { computed } from 'vue'
import { useRoute } from 'vue-router'
import CaseDetailPanel from '../components/cases/CaseDetailPanel.vue'
import { useSessionStore } from '../stores/session'

const route = useRoute()
const session = useSessionStore()
const caseId = computed(() => Number(route.params.id))
</script>

<template>
  <CaseDetailPanel
    :case-id="caseId"
    :is-coordinator="Boolean(session.user?.puede_acceder_coordinacion)"
  />
</template>
