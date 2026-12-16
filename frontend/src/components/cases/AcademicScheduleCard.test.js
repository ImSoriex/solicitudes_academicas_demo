import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import AcademicScheduleCard from './AcademicScheduleCard.vue'

function context(overrides = {}) {
  return {
    estado_cobertura: 'COMPLETA',
    contexto: {
      programas: ['Programa sintético'],
      creditos_inscritos: '8.00',
      fuente: 'DEMO_SINTETICO',
      consultado_en: '2026-11-04T15:00:00Z',
      inscripciones_completas: true,
    },
    antiguedad_horas: 2,
    datos_obsoletos: false,
    advertencias: [],
    inscripciones: [
      {
        id: 1,
        estado_banner: 'INSCRITO',
        fuente: 'DEMO_SINTETICO',
        seccion: {
          nrc: '91002',
          componente: 'TEORIA',
          liga_nrc: 'CMP11-T',
          liga_rel: null,
          curso: { codigo: 'CMP-D110', nombre: 'Programación Aplicada' },
          horarios: [
            {
              id: 3,
              dia_semana: 1,
              hora_inicio: '10:00:00',
              hora_fin: '11:20:00',
            },
          ],
        },
      },
    ],
    ...overrides,
  }
}

describe('AcademicScheduleCard', () => {
  it('muestra la cuadrícula y deja los metadatos completos bajo demanda', () => {
    const wrapper = mount(AcademicScheduleCard, {
      props: { academicContext: context() },
    })

    expect(wrapper.find('.academic-schedule-card .badge').exists()).toBe(false)
    expect(wrapper.get('.schedule-data-details').element.open).toBe(false)
    expect(wrapper.get('.schedule-data-details summary').text()).toBe('Información de los datos')
    expect(wrapper.get('.schedule-data-detail-body').text()).toContain('Registro importado: completo')
    expect(wrapper.get('.schedule-data-detail-body').text()).toContain('DEMO_SINTETICO')
    expect(wrapper.text()).toContain('CMP-D110')
    expect(wrapper.get('.weekly-timetable').exists()).toBe(true)
    expect(wrapper.text()).toContain('Lunes')
    expect(wrapper.get('.schedule-event').text()).toContain('10:00–11:20')
    const timeMarks = wrapper.findAll('.schedule-time-axis span')
    expect(timeMarks[0].attributes('style')).toContain('transform: none')
    expect(timeMarks.at(-1).attributes('style')).toContain('translateY(-100%)')
  })

  it('no interpreta una carga parcial vacía como horario libre', () => {
    const wrapper = mount(AcademicScheduleCard, {
      props: {
        academicContext: context({
          estado_cobertura: 'INCOMPLETA',
          inscripciones: [],
          advertencias: ['La lista de inscripciones es parcial.'],
        }),
      },
    })

    expect(wrapper.text()).toContain('Datos parciales')
    expect(wrapper.text()).toContain('La lista de inscripciones es parcial.')
    expect(wrapper.text()).toContain('No hay inscripciones visibles en la última importación')
  })

  it('proyecta una sección propuesta y marca sus cruces con materias inscritas', () => {
    const wrapper = mount(AcademicScheduleCard, {
      props: {
        academicContext: context(),
        proposedSections: [{
          id: 20,
          nrc: '92020',
          curso: { codigo: 'CMP-D130', nombre: 'Alternativa' },
          horarios: [{
            id: 8,
            dia_semana: 1,
            hora_inicio: '10:30:00',
            hora_fin: '11:30:00',
          }],
        }],
      },
    })

    const proposed = wrapper.get('.schedule-event-proposed')
    expect(proposed.classes()).toContain('schedule-event-conflict')
    expect(proposed.text()).toContain('CMP-D130')
    expect(proposed.text()).toContain('Cruce: CMP-D110')
    expect(wrapper.text()).not.toContain('Propuesta con cruce')
  })

  it('mantiene inmóvil la grilla al activar una candidata dentro del rango calculado', async () => {
    const candidate = {
      id: 21,
      nrc: '92021',
      curso: { codigo: 'CMP-D130', nombre: 'Alternativa' },
      horarios: [{
        id: 9,
        dia_semana: 2,
        hora_inicio: '07:00:00',
        hora_fin: '08:30:00',
      }],
    }
    const wrapper = mount(AcademicScheduleCard, {
      props: {
        academicContext: context(),
        candidateSections: [candidate],
      },
    })

    const registeredStyle = wrapper.get('.schedule-event').attributes('style')
    const gridStyle = wrapper.get('.schedule-time-axis').attributes('style')
    await wrapper.setProps({ proposedSections: [candidate] })

    expect(wrapper.get('.schedule-event:not(.schedule-event-proposed)').attributes('style'))
      .toBe(registeredStyle)
    expect(wrapper.get('.schedule-time-axis').attributes('style')).toBe(gridStyle)
    expect(wrapper.get('.schedule-event-proposed').exists()).toBe(true)
  })
})
