<script setup>
import { computed } from 'vue'

const props = defineProps({
  schedules: {
    type: Array,
    default: () => [],
  },
})

const dayNames = {
  1: 'lunes',
  2: 'martes',
  3: 'miércoles',
  4: 'jueves',
  5: 'viernes',
  6: 'sábado',
  7: 'domingo',
}

function shortTime(value) {
  return value ? String(value).slice(0, 5) : '—'
}

function joinDays(days) {
  const labels = days.map((day) => dayNames[day] || `día ${day}`)
  if (labels.length < 2) return labels[0] || ''
  return `${labels.slice(0, -1).join(', ')} y ${labels.at(-1)}`
}

const groups = computed(() => {
  const byTime = new Map()
  for (const block of props.schedules) {
    const key = `${block.hora_inicio}|${block.hora_fin}`
    const current = byTime.get(key) || {
      days: new Set(),
      start: block.hora_inicio,
      end: block.hora_fin,
    }
    current.days.add(Number(block.dia_semana))
    byTime.set(key, current)
  }
  return [...byTime.values()]
    .map((group) => ({
      days: [...group.days].sort((left, right) => left - right),
      start: group.start,
      end: group.end,
    }))
    .sort((left, right) => (
      left.days[0] - right.days[0]
      || String(left.start).localeCompare(String(right.start))
    ))
})
</script>

<template>
  <div class="section-schedule">
    <strong class="d-block small">Horario</strong>
    <ul v-if="groups.length" class="list-unstyled small text-body-secondary mb-0">
      <li v-for="group in groups" :key="`${group.days.join('-')}-${group.start}-${group.end}`">
        {{ joinDays(group.days) }} · {{ shortTime(group.start) }}–{{ shortTime(group.end) }}
      </li>
    </ul>
    <span v-else class="d-block small text-warning-emphasis">
      Horario no disponible en la plataforma
    </span>
  </div>
</template>
