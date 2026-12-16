import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it, vi } from 'vitest'

const mocks = vi.hoisted(() => ({
  get: vi.fn(),
  post: vi.fn(),
}))

vi.mock('../api', () => ({
  api: mocks,
}))

import { useRequestsStore } from './requests'
import { useNotificationsStore } from './notifications'

describe('requests store', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    mocks.get.mockReset()
    mocks.post.mockReset()
  })

  it('carga detalle, eventos y alternativas como una sola vista del caso', async () => {
    mocks.get.mockImplementation(async (path) => ({
      data: {
        '/solicitudes/8': { id: 8, version: 3 },
        '/solicitudes/8/eventos': [{ id: 1 }],
        '/solicitudes/8/alternativas': [{ id: 20, estado: 'PENDIENTE' }],
      }[path],
    }))
    const store = useRequestsStore()

    const result = await store.loadCase(8, false)

    expect(mocks.get).toHaveBeenCalledTimes(3)
    expect(result.item).toEqual({ id: 8, version: 3 })
    expect(result.events).toEqual([{ id: 1 }])
    expect(result.alternatives).toEqual([{ id: 20, estado: 'PENDIENTE' }])
    expect(store.alternatives).toEqual(result.alternatives)
  })

  it('al abrir como coordinación marca el caso leído y refresca la campana', async () => {
    mocks.get.mockImplementation(async (path) => ({
      data: {
        '/coordinacion/solicitudes/8': {
          id: 8,
          version: 3,
          novedad: { categoria: 'ACLARACION_RESPONDIDA' },
        },
        '/solicitudes/8/eventos': [{ id: 1 }],
        '/coordinacion/solicitudes/8/contexto-academico': null,
        '/solicitudes/8/alternativas': [],
        '/notificaciones': {
          items: [{ id: 90, solicitud_id: 9 }],
          no_leidas: 1,
        },
      }[path],
    }))
    mocks.post.mockResolvedValue({ data: { marcadas: 1 } })
    const store = useRequestsStore()
    const notifications = useNotificationsStore()
    store.coordinatorItems = [
      { id: 8, novedad: { categoria: 'ACLARACION_RESPONDIDA' } },
    ]

    const result = await store.loadCase(8, true)

    expect(mocks.post).toHaveBeenCalledWith(
      '/notificaciones/solicitudes/8/lectura',
    )
    expect(store.coordinatorItems[0].novedad).toBeNull()
    expect(store.current.novedad).toBeNull()
    expect(result.item.novedad).toBeNull()
    expect(mocks.get).toHaveBeenCalledWith('/notificaciones', {
      params: { limite: 30 },
    })
    expect(notifications.unreadCount).toBe(1)
  })
})
