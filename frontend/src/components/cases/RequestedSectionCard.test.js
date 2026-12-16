import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import RequestedSectionCard from './RequestedSectionCard.vue'

describe('RequestedSectionCard', () => {
  it('separa cupo publicado, inscritos y capacidad física', () => {
    const wrapper = mount(RequestedSectionCard, {
      props: {
        isCoordinator: true,
        section: {
          nrc: '2673',
          componente: 'TEORIA',
          capacidad_fisica: 30,
          cupo_publicado: 20,
          inscritos: 22,
          cupos_disponibles: -2,
          fuente: 'BANNER_AULAS_XLSX',
          consultado_en: '2026-11-05T14:00:00Z',
          horarios: [
            { dia_semana: 1, hora_inicio: '08:00:00', hora_fin: '09:25:00' },
            { dia_semana: 3, hora_inicio: '08:00:00', hora_fin: '09:25:00' },
          ],
        },
      },
    })

    expect(wrapper.text()).toContain('NRC 2673')
    expect(wrapper.findAll('dt').map((item) => item.text())).toEqual([
      'Disponibles',
      'Ocupados',
      'Ofertados',
      'Capacidad física',
    ])
    expect(wrapper.findAll('dd').map((item) => item.text())).toEqual(['-2', '22', '20', '30'])
    expect(wrapper.text()).not.toContain('pueden habilitarse hasta 8 cupos efectivos')
    expect(wrapper.text()).toContain('2 sobre el cupo publicado')
    expect(wrapper.text()).toContain('lunes y miércoles · 08:00–09:25')
  })

  it('oculta la capacidad física y la fuente técnica al estudiante', () => {
    const wrapper = mount(RequestedSectionCard, {
      props: {
        section: {
          nrc: '2673',
          componente: 'TEORIA',
          capacidad_fisica: 30,
          cupo_publicado: 20,
          inscritos: 18,
          cupos_disponibles: 2,
          liga_nrc: 'T-1',
          liga_rel: 'L-1',
          fuente: 'BANNER_AULAS_XLSX',
          consultado_en: '2026-11-05T14:00:00Z',
        },
      },
    })

    expect(wrapper.text()).not.toContain('Capacidad física')
    expect(wrapper.text()).not.toContain('sin superar la capacidad física')
    expect(wrapper.text()).not.toContain('BANNER_AULAS_XLSX')
    expect(wrapper.text()).not.toContain('T-1')
    expect(wrapper.text()).not.toContain('L-1')
    expect(wrapper.text()).toContain('Datos actualizados el')
  })

  it('presenta todos los componentes de una combinación ligada', () => {
    const wrapper = mount(RequestedSectionCard, {
      props: {
        isCoordinator: true,
        sections: [
          {
            id: 1,
            nrc: '3001',
            componente: 'TEORIA',
            liga_nrc: 'T-1',
            liga_rel: 'L-1',
            cupos_disponibles: 2,
          },
          {
            id: 2,
            nrc: '3002',
            componente: 'LABORATORIO',
            liga_nrc: 'L-1',
            liga_rel: 'T-1',
            cupos_disponibles: 1,
          },
        ],
      },
    })

    expect(wrapper.get('#requested-section-title').text()).toBe('Secciones solicitadas')
    expect(wrapper.text()).toContain('NRC 3001')
    expect(wrapper.text()).toContain('NRC 3002')
    expect(wrapper.text()).toContain('requiere L-1')
    expect(wrapper.text()).toContain('requiere T-1')
  })
})
