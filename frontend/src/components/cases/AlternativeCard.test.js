import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { useRequestsStore } from '../../stores/requests'
import AlternativeCard from './AlternativeCard.vue'

function alternative() {
  return {
    id: 9,
    tipo: 'MISMO_CURSO',
    estado: 'PENDIENTE',
    explicacion: 'Combinación completa de teoría y ejercicio.',
    requiere_gestion_previa: false,
    advertencias: ['Existe un cruce que no bloquea la propuesta.'],
    fuente_contexto: 'DEMO_SINTETICO',
    corte_contexto_en: '2026-11-04T15:00:00Z',
    cobertura_contexto: 'COMPLETA',
    respuesta_estudiante: null,
    creado_en: '2026-11-04T16:00:00Z',
    proponente: { nombre: 'Coordinación Demo' },
    componentes: [
      {
        seccion_id: 101,
        seccion: {
          curso: { codigo: 'CMP-D130' },
          nrc: '91021',
          componente: 'TEORIA',
          capacidad_fisica: 30,
          cupo_publicado: 20,
          inscritos: 19,
          cupos_disponibles: 1,
          liga_nrc: 'T',
          liga_rel: 'E',
          horarios: [
            { dia_semana: 2, hora_inicio: '14:00:00', hora_fin: '15:25:00' },
            { dia_semana: 4, hora_inicio: '14:00:00', hora_fin: '15:25:00' },
          ],
        },
      },
    ],
  }
}

function mountCard({ coordinator = false } = {}) {
  const pinia = createPinia()
  setActivePinia(pinia)
  const requests = useRequestsStore()
  requests.answerAlternative = vi.fn(async () => ({ estado: 'ACEPTADA' }))
  requests.withdrawAlternative = vi.fn(async () => ({ estado: 'RETIRADA' }))
  const wrapper = mount(AlternativeCard, {
    props: {
      alternative: alternative(),
      caseItem: {
        version: 5,
        accion_pendiente: 'ESTUDIANTE_RESPONDER_ALTERNATIVA',
        acciones_disponibles: coordinator ? ['PROPONER_ALTERNATIVA'] : ['CANCELAR'],
      },
      isCoordinator: coordinator,
    },
    global: { plugins: [pinia] },
  })
  return { wrapper, requests }
}

afterEach(() => vi.restoreAllMocks())

describe('AlternativeCard', () => {
  it('acepta sin afirmar que ya hubo inscripción', async () => {
    const { wrapper, requests } = mountCard()

    expect(wrapper.text()).toContain('Existe un cruce que no bloquea')
    expect(wrapper.text()).not.toContain('DEMO_SINTETICO')
    expect(wrapper.text()).toContain('Datos actualizados el')
    expect(wrapper.text()).toContain('TEORIA · 1 disponible')
    expect(wrapper.text()).toContain('martes y jueves · 14:00–15:25')
    expect(wrapper.text()).not.toContain('Liga T')
    const accept = wrapper.findAll('button').find(
      (button) => button.text() === 'Aceptar alternativa',
    )
    await accept.trigger('click')
    await flushPromises()

    expect(requests.answerAlternative).toHaveBeenCalledWith(9, {
      version: 5,
      decision: 'ACEPTAR',
      explicacion: '',
    })
    expect(wrapper.emitted('updated')).toHaveLength(1)
  })

  it('exige y envía la explicación de rechazo', async () => {
    const { wrapper, requests } = mountCard()
    const reject = wrapper.findAll('button').find(
      (button) => button.text() === 'No me sirve',
    )
    await reject.trigger('click')
    await wrapper.get('textarea').setValue('Tengo una actividad externa fija.')
    await wrapper.get('form').trigger('submit')
    await flushPromises()

    expect(requests.answerAlternative).toHaveBeenCalledWith(9, {
      version: 5,
      decision: 'RECHAZAR',
      explicacion: 'Tengo una actividad externa fija.',
    })
  })

  it('permite al responsable retirar una propuesta pendiente con motivo', async () => {
    const { wrapper, requests } = mountCard({ coordinator: true })
    expect(wrapper.text()).toContain('DEMO_SINTETICO')
    expect(wrapper.text()).toContain('Liga T')
    expect(wrapper.text()).toContain('Disponibles')
    expect(wrapper.text()).toContain('Ocupados')
    expect(wrapper.text()).toContain('Ofertados')
    expect(wrapper.text()).toContain('Capacidad física')
    expect(wrapper.text()).toContain('1 cupo disponible para inscripción inmediata')
    await wrapper.get('button').trigger('click')
    await wrapper.get('textarea').setValue('La disponibilidad cambió.')
    await wrapper.get('form').trigger('submit')
    await flushPromises()

    expect(requests.withdrawAlternative).toHaveBeenCalledWith(9, {
      version: 5,
      detalle: 'La disponibilidad cambió.',
    })
  })
})
