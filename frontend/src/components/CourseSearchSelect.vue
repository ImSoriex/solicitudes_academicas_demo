<script setup>
import { computed } from 'vue'
import VueSelect from 'vue-select'
import 'vue-select/dist/vue-select.css'

const props = defineProps({
  courses: {
    type: Array,
    required: true,
  },
  disabled: {
    type: Boolean,
    default: false,
  },
  excludedCourseIds: {
    type: Array,
    default: () => [],
  },
  inputId: {
    type: String,
    required: true,
  },
  invalid: {
    type: Boolean,
    default: false,
  },
  modelValue: {
    type: Number,
    default: undefined,
  },
  placeholder: {
    type: String,
    default: 'Escribe un código o nombre',
  },
})

const emit = defineEmits(['update:modelValue'])

const courseOptions = computed(() => props.courses.map((course) => ({
  ...course,
  label: `${course.codigo} — ${course.nombre}`,
})))
const selectedCourse = computed(() => courseOptions.value.find(
  (course) => course.id === props.modelValue,
))
const excludedIds = computed(() => new Set(props.excludedCourseIds))

function isSelectable(course) {
  return course.id === props.modelValue || !excludedIds.value.has(course.id)
}

function updateCourse(course) {
  emit('update:modelValue', course?.id)
}
</script>

<template>
  <VueSelect
    class="course-search-select"
    :class="{ 'is-invalid': invalid }"
    :disabled="disabled"
    :get-option-key="(course) => course.id"
    :input-id="inputId"
    label="label"
    :model-value="selectedCourse"
    :options="courseOptions"
    :placeholder="placeholder"
    :selectable="isSelectable"
    @update:model-value="updateCourse"
  >
    <template #no-options>Sin materias coincidentes.</template>
  </VueSelect>
</template>
