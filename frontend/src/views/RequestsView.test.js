import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { describe, expect, it, vi } from 'vitest'
import { useRequestsStore } from '../stores/requests'
import RequestsView from './RequestsView.vue'

const RouterLinkStub = {
  props: ['to'],
  template: '<a :href="to"><slot /></a>',
}

function requestItem({ id, period, state, action }) {
  return {
    id,
    codigo_publico: `SOL-${id}`,
    estado: state,
    accion_pendiente: action,
    curso: { codigo: `CUR-${id}`, nombre: `Curso ${id}` },
    periodo: period,
    secciones_preferidas: [],
    seccion_preferida: null,
    explicacion: `Explicación ${id}`,
    actualizado_en: '2026-11-23T14:00:00Z',
  }
}

describe('RequestsView', () => {
  it('agrupa por periodo y distingue visualmente estado y acción pendiente', async () => {
    const pinia = createPinia()
    setActivePinia(pinia)
    const requests = useRequestsStore()
    requests.ownItems = [
      requestItem({
        id: 1,
        period: { id: 10, codigo: '2026-2', nombre: 'Segundo semestre 2026' },
        state: 'ESPERA_INSCRIPCION',
        action: 'ESTUDIANTE_INSCRIBIR',
      }),
      requestItem({
        id: 2,
        period: { id: 10, codigo: '2026-2', nombre: 'Segundo semestre 2026' },
        state: 'CERRADA',
        action: null,
      }),
      requestItem({
        id: 3,
        period: { id: 9, codigo: '2026-1', nombre: 'Primer semestre 2026' },
        state: 'EN_REVISION',
        action: 'COORDINACION_REVISAR',
      }),
    ]
    requests.loadOwn = vi.fn(async () => undefined)

    const wrapper = mount(RequestsView, {
      global: {
        plugins: [pinia],
        stubs: { RouterLink: RouterLinkStub },
      },
    })
    await flushPromises()

    const groups = wrapper.findAll('.request-period-group')
    const newRequestButton = wrapper.find('a[href="/solicitudes/nueva"]')
    expect(groups).toHaveLength(2)
    expect(newRequestButton.exists()).toBe(true)
    expect(newRequestButton.classes()).toEqual(expect.arrayContaining([
      'btn-danger',
      'btn-lg',
      'new-request-button',
    ]))
    expect(newRequestButton.find('.fa-plus').exists()).toBe(true)
    expect(groups[0].text()).toContain('Segundo semestre 2026')
    expect(groups[0].text()).toContain('2 solicitudes')
    expect(groups[1].text()).toContain('Primer semestre 2026')
    expect(wrapper.find('.text-bg-warning').text()).toContain('ESPERA INSCRIPCION')
    expect(wrapper.find('.text-bg-success').text()).toBe('CERRADA')
    expect(wrapper.find('.text-bg-primary').text()).toContain('Debes intentar inscribirte')
    expect(requests.loadOwn).toHaveBeenCalledOnce()
  })
})
