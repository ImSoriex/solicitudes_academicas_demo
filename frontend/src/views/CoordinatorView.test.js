import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'
import CoordinatorView from './CoordinatorView.vue'
import { useCatalogStore } from '../stores/catalog'
import { useRequestsStore } from '../stores/requests'
import { useSessionStore } from '../stores/session'

function makeCase(id, overrides = {}) {
  return {
    id,
    codigo_publico: `SOL-${id}`,
    estado: 'RECIBIDA',
    accion_pendiente: 'COORDINACION_REVISAR',
    actualizado_en: '2026-10-19T12:00:00Z',
    curso: { id, codigo: `CMP-${id}`, nombre: `Materia ${id}` },
    seccion_preferida: { id, nrc: `900${id}`, componente: 'TEORIA' },
    estudiante: {
      codigo_demo: `DEMO-${id}`,
      usuario: { nombre: `Estudiante ${id}`, email: `e${id}@example.com` },
    },
    periodo: { id: 1, codigo: 'P-1', nombre: 'Periodo demo' },
    responsable: null,
    ...overrides,
  }
}

async function mountView({
  initialUrl = '/coordinacion',
  items = [makeCase(1), makeCase(2)],
  loadError,
  stubs = { CaseDetailPanel: true },
  sessionUser = { es_coordinador: false, es_colaborador: true },
} = {}) {
  const pinia = createPinia()
  setActivePinia(pinia)
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/coordinacion', component: CoordinatorView },
      { path: '/solicitudes/:id', component: { template: '<div />' } },
    ],
  })
  await router.push(initialUrl)
  await router.isReady()

  const requests = useRequestsStore()
  const session = useSessionStore()
  session.user = sessionUser
  session.initialized = true
  requests.loadCoordinatorInbox = vi.fn(async (params) => {
    if (loadError) throw loadError
    const response = {
      items,
      page: params.page,
      page_size: params.page_size,
      total: items.length,
      pages: items.length ? 3 : 0,
    }
    requests.coordinatorItems = response.items
    requests.coordinatorPagination = {
      page: response.page,
      page_size: response.page_size,
      total: response.total,
      pages: response.pages,
    }
    return response
  })
  requests.loadCase = vi.fn(async (id) => ({
    item: {
      ...items.find((item) => item.id === id),
      version: 1,
      explicacion: 'Explicación del caso.',
      creado_en: '2026-10-19T11:00:00Z',
      acciones_disponibles: [],
    },
    events: [],
  }))
  requests.loadEligibleAssignees = vi.fn(async () => [])
  requests.assignCase = vi.fn(async () => undefined)

  const catalog = useCatalogStore()
  catalog.courses = items.map((item) => item.curso)
  catalog.loaded = true
  catalog.load = vi.fn(async () => undefined)

  const wrapper = mount(CoordinatorView, {
    global: {
      plugins: [pinia, router],
      stubs,
    },
  })
  await flushPromises()
  return { wrapper, router, requests }
}

describe('CoordinatorView', () => {
  beforeEach(() => vi.useRealTimers())
  afterEach(() => vi.restoreAllMocks())

  it('cambia entre tabla y panel conservando los filtros', async () => {
    const { wrapper, router, requests } = await mountView({
      initialUrl: '/coordinacion?estado=RECIBIDA&curso_id=1&q=Estudiante&page=2&page_size=10',
    })
    const callsBefore = requests.loadCoordinatorInbox.mock.calls.length

    await wrapper.get('button[aria-pressed="false"]').trigger('click')
    await flushPromises()

    expect(router.currentRoute.value.query).toMatchObject({
      view: 'split',
      estado: 'RECIBIDA',
      curso_id: '1',
      q: 'Estudiante',
      page: '2',
      page_size: '10',
    })
    expect(requests.loadCoordinatorInbox).toHaveBeenCalledTimes(callsBefore)
  })

  it('sincroniza filtros en la URL y regresa a la página 1', async () => {
    const { wrapper, router } = await mountView({
      initialUrl: '/coordinacion?page=3&page_size=25',
    })

    await wrapper.get('button[aria-pressed="false"][class*="btn-outline-secondary"]').trigger('click')
    await flushPromises()

    expect(router.currentRoute.value.query.page).toBe('1')
    expect(router.currentRoute.value.query.estado).toBe('RECIBIDA')
  })

  it('usa Mis casos para apoyo y permite consultar todos los casos de la unidad', async () => {
    const { wrapper, router, requests } = await mountView()

    expect(requests.loadCoordinatorInbox).toHaveBeenLastCalledWith(
      expect.objectContaining({ asignacion: 'MIOS' }),
    )
    await wrapper.get('#coordinator-assignment').setValue('TODOS')
    await flushPromises()

    expect(router.currentRoute.value.query.asignacion).toBe('TODOS')
    expect(requests.loadCoordinatorInbox).toHaveBeenLastCalledWith(
      expect.objectContaining({ asignacion: 'TODOS' }),
    )
  })

  it('usa Todos por defecto para un coordinador titular', async () => {
    const { requests } = await mountView({
      sessionUser: { es_coordinador: true, es_colaborador: false },
    })

    expect(requests.loadCoordinatorInbox).toHaveBeenLastCalledWith(
      expect.objectContaining({ asignacion: 'TODOS' }),
    )
  })

  it('filtra y ordena la bandeja por novedades desde la URL', async () => {
    const { wrapper, router, requests } = await mountView({
      initialUrl: '/coordinacion?page=3',
    })

    await wrapper.get('#coordinator-only-novelty').setValue(true)
    await flushPromises()

    expect(router.currentRoute.value.query).toMatchObject({
      novedades: '1',
      page: '1',
    })
    expect(requests.loadCoordinatorInbox).toHaveBeenLastCalledWith(
      expect.objectContaining({ con_novedades: true }),
    )

    await wrapper.get('#coordinator-order').setValue('NOVEDAD_RECIENTE')
    await flushPromises()

    expect(router.currentRoute.value.query.orden).toBe('NOVEDAD_RECIENTE')
    expect(requests.loadCoordinatorInbox).toHaveBeenLastCalledWith(
      expect.objectContaining({
        con_novedades: true,
        orden: 'NOVEDAD_RECIENTE',
      }),
    )
  })

  it('aplica debounce a la búsqueda y conserva el valor en q', async () => {
    vi.useFakeTimers()
    const { wrapper, router } = await mountView({
      initialUrl: '/coordinacion?page=4',
    })

    await wrapper.get('#coordinator-search').setValue('  Estudiante Uno  ')
    await vi.advanceTimersByTimeAsync(349)
    expect(router.currentRoute.value.query.q).toBeUndefined()
    await vi.advanceTimersByTimeAsync(1)
    await flushPromises()

    expect(router.currentRoute.value.query.q).toBe('Estudiante Uno')
    expect(router.currentRoute.value.query.page).toBe('1')
  })

  it('sincroniza la materia buscable y vuelve a la página 1', async () => {
    const { wrapper, router } = await mountView({
      initialUrl: '/coordinacion?page=3',
    })

    await wrapper.get('#coordinator-course').trigger('focus')
    await wrapper.get('#coordinator-course').setValue('CMP-1')
    await flushPromises()
    await wrapper.get('.vs__dropdown-option').trigger('click')
    await flushPromises()

    expect(router.currentRoute.value.query.curso_id).toBe('1')
    expect(router.currentRoute.value.query.page).toBe('1')
  })

  it('actualiza la página desde la paginación', async () => {
    const { wrapper, router } = await mountView()

    await wrapper.get('button[aria-label="Página siguiente"]').trigger('click')
    await flushPromises()

    expect(router.currentRoute.value.query.page).toBe('2')
  })

  it('selecciona el primer caso al abrir el panel', async () => {
    const { router } = await mountView({
      initialUrl: '/coordinacion?view=split',
    })

    expect(router.currentRoute.value.query.caso).toBe('1')
  })

  it('cambia el caso seleccionado y mantiene el detalle en el split view', async () => {
    const { wrapper, router } = await mountView({
      initialUrl: '/coordinacion?view=split',
      stubs: {},
    })

    await wrapper.findAll('.coordinator-case-item')[1].trigger('click')
    await flushPromises()
    expect(router.currentRoute.value.query.caso).toBe('2')
    expect(wrapper.find('.coordinator-list-pane').exists()).toBe(true)
    expect(wrapper.find('.coordinator-detail-pane').exists()).toBe(true)
    expect(wrapper.find('button[aria-label="Cerrar detalle"]').exists()).toBe(false)
  })

  it('muestra el estado vacío', async () => {
    const { wrapper } = await mountView({ items: [] })

    expect(wrapper.text()).toContain('No hay solicitudes que coincidan')
  })

  it('muestra el error de carga de la bandeja', async () => {
    const { wrapper } = await mountView({
      loadError: new Error('Fallo de bandeja'),
    })

    expect(wrapper.get('[role="alert"]').text()).toContain('Fallo de bandeja')
  })

  it('recarga la lista cuando el detalle informa una acción', async () => {
    const { wrapper, requests } = await mountView({
      initialUrl: '/coordinacion?view=split',
      stubs: {
        CoordinatorSplitView: {
          emits: ['case-updated'],
          template: '<button id="updated" @click="$emit(\'case-updated\')">Actualizar</button>',
        },
      },
    })
    const callsBefore = requests.loadCoordinatorInbox.mock.calls.length

    await wrapper.get('#updated').trigger('click')
    await flushPromises()

    expect(requests.loadCoordinatorInbox.mock.calls.length).toBe(callsBefore + 1)
  })
})
