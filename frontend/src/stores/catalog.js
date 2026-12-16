import { defineStore } from 'pinia'
import { api } from '../api'

export const useCatalogStore = defineStore('catalog', {
  state: () => ({
    courses: [],
    loaded: false,
    periods: [],
    sections: [],
  }),

  actions: {
    async load() {
      if (this.loaded) {
        return
      }

      const [periods, courses, sections] = await Promise.all([
        api.get('/periodos'),
        api.get('/cursos'),
        api.get('/secciones'),
      ])

      this.periods = periods.data
      this.courses = courses.data
      this.sections = sections.data
      this.loaded = true
    },
  },
})
