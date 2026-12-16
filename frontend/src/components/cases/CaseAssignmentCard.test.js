import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { useRequestsStore } from '../../stores/requests'
import CaseAssignmentCard from './CaseAssignmentCard.vue'

function mountCard({ loadError } = {}) {
  const pinia = createPinia()
  setActivePinia(pinia)
  const requests = useRequestsStore()
  requests.loadEligibleAssignees = vi.fn(async () => {
    if (loadError) throw loadError
    return [
      {
        id: 2,
        nombre: 'Coordinación Uno',
        email: 'coord@example.com',
        es_coordinador_titular: true,
      },
      {
        id: 3,
        nombre: 'Apoyo Demo',
        email: 'apoyo@example.com',
        es_coordinador_titular: false,
      },
    ]
  })
  requests.assignCase = vi.fn(async () => ({ id: 7, responsable_id: 3, version: 5 }))
  const wrapper = mount(CaseAssignmentCard, {
    props: {
      open: true,
      caseItem: {
        id: 7,
        version: 4,
        responsable_id: 2,
      },
    },
    global: { plugins: [pinia] },
  })
  return { requests, wrapper }
}

afterEach(() => vi.restoreAllMocks())

describe('CaseAssignmentCard', () => {
  it('envía versión y responsable seleccionado', async () => {
    const { requests, wrapper } = mountCard()
    await flushPromises()

    expect(wrapper.text()).toContain('Coordinador titular')
    expect(wrapper.text()).toContain('prevalece sobre el reparto automático')
    await wrapper.get('select').setValue('3')
    await wrapper.get('form').trigger('submit')
    await flushPromises()

    expect(requests.assignCase).toHaveBeenCalledWith(7, {
      version: 4,
      responsable_id: 3,
    })
    expect(wrapper.emitted('assigned')[0][0]).toMatchObject({
      responsable_id: 3,
      version: 5,
    })
  })

  it('no revela la tarjeta cuando la API niega la potestad', async () => {
    const denied = new Error('Solicitud no encontrada')
    denied.status = 404
    const { wrapper } = mountCard({ loadError: denied })
    await flushPromises()

    expect(wrapper.find('.case-assignment-modal').exists()).toBe(false)
  })
})
