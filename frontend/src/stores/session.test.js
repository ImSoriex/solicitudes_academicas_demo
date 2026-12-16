import { createPinia, setActivePinia } from 'pinia'
import { describe, expect, it } from 'vitest'
import { useSessionStore } from './session'

describe('session homePath', () => {
  it('envía al colaborador a coordinación sin llamarlo coordinador', () => {
    setActivePinia(createPinia())
    const session = useSessionStore()
    session.user = {
      es_estudiante: false,
      es_coordinador: false,
      es_colaborador: true,
      puede_acceder_coordinacion: true,
    }

    expect(session.homePath).toBe('/coordinacion')
    expect(session.user.es_coordinador).toBe(false)
  })

  it('envía al perfil global al dashboard sin convertirlo en coordinador', () => {
    setActivePinia(createPinia())
    const session = useSessionStore()
    session.user = {
      es_estudiante: false,
      es_coordinador: false,
      es_colaborador: false,
      puede_acceder_coordinacion: false,
      puede_ver_dashboard_global: true,
    }

    expect(session.homePath).toBe('/analitica')
    expect(session.user.es_coordinador).toBe(false)
  })

  it('envía a coordinación antes que a analítica cuando el perfil tiene ambos accesos', () => {
    setActivePinia(createPinia())
    const session = useSessionStore()
    session.user = {
      es_estudiante: false,
      es_coordinador: true,
      puede_acceder_coordinacion: true,
      puede_ver_dashboard_global: true,
    }

    expect(session.homePath).toBe('/coordinacion')
  })
})
