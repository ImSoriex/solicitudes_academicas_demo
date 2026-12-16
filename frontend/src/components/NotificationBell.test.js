import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import NotificationBell from './NotificationBell.vue'
import { api } from '../api'

vi.mock('../api', () => ({
  api: {
    get: vi.fn(),
    post: vi.fn(),
  },
}))

const unread = {
  id: 7,
  solicitud_id: 12,
  evento_id: 20,
  codigo_solicitud: 'SOL-DEMO',
  titulo: 'Necesitamos una aclaración',
  mensaje: 'Coordinación solicitó información adicional. Caso SOL-DEMO.',
  leida_en: null,
  creado_en: '2026-11-04T14:00:00Z',
}

function mountBell() {
  const pinia = createPinia()
  setActivePinia(pinia)
  return mount(NotificationBell, {
    global: {
      plugins: [pinia],
      stubs: {
        RouterLink: {
          props: ['to'],
          emits: ['click'],
          template: '<a :href="to" @click.prevent="$emit(\'click\')"><slot /></a>',
        },
      },
    },
  })
}

describe('NotificationBell', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    api.get.mockResolvedValue({
      data: { items: [unread], no_leidas: 1 },
    })
    api.post.mockResolvedValue({
      data: { ...unread, leida_en: '2026-11-04T14:05:00Z' },
    })
  })

  it('carga, muestra el contador y marca lectura al abrir el caso', async () => {
    const wrapper = mountBell()
    await flushPromises()

    expect(api.get).toHaveBeenCalledWith('/notificaciones', {
      params: { limite: 30 },
    })
    expect(wrapper.text()).toContain('1')

    await wrapper.get('.notification-trigger').trigger('click')
    expect(wrapper.text()).toContain('Necesitamos una aclaración')
    await wrapper.get('.notification-item').trigger('click')
    await flushPromises()

    expect(api.post).toHaveBeenCalledWith('/notificaciones/7/lectura')
    expect(wrapper.find('.notification-badge').exists()).toBe(false)
  })
})
