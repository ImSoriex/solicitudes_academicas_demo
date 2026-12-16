import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, describe, expect, it, vi } from 'vitest'
import CaseDetailPanel from './CaseDetailPanel.vue'
import { useCatalogStore } from '../../stores/catalog'
import { useRequestsStore } from '../../stores/requests'

function makeDetail(state = 'EN_REVISION', actions = ['TOMAR']) {
  return {
    id: 1,
    codigo_publico: 'SOL-1',
    estado: state,
    version: 1,
    explicacion: 'Explicación extensa del caso.',
    creado_en: '2026-10-19T11:00:00Z',
    accion_pendiente: state === 'CERRADA' ? null : 'COORDINACION_REVISAR',
    contexto_accion_pendiente: null,
    resultado: state === 'CERRADA' ? 'MATERIA_SOLICITADA' : null,
    fuente_resultado: state === 'CERRADA' ? 'COORDINADOR_MANUAL' : null,
    detalle_resultado: state === 'CERRADA' ? 'Resultado confirmado.' : null,
    acciones_disponibles: actions,
    curso: { id: 1, codigo: 'CMP-1', nombre: 'Materia demo' },
    periodo: { id: 1, codigo: 'P-1', nombre: 'Periodo demo' },
    seccion_preferida: {
      id: 10,
      nrc: '9001',
      componente: 'TEORIA',
      capacidad_fisica: 30,
      cupo_publicado: 20,
      inscritos: 22,
      cupos_disponibles: -2,
      fuente: 'FUENTE_PRUEBA',
      consultado_en: '2026-11-05T14:00:00Z',
    },
    responsable: null,
    estudiante: {
      codigo_demo: 'DEMO-1',
      usuario: { nombre: 'Estudiante Uno', email: 'e1@example.com' },
    },
  }
}

function mountPanel({
  detail = makeDetail(),
  error,
  isCoordinator = true,
  alternatives = [],
  academicContext = null,
  displayMode = 'full',
} = {}) {
  const pinia = createPinia()
  setActivePinia(pinia)
  const requests = useRequestsStore()
  const catalog = useCatalogStore()
  catalog.loaded = true
  catalog.courses = [detail.curso]
  catalog.sections = []
  requests.loadCase = vi.fn(async () => {
    if (error) throw error
    return {
      item: detail,
      events: [],
      alternatives,
      academicContext,
    }
  })
  requests.performAction = vi.fn(async () => detail)
  requests.loadEligibleAssignees = vi.fn(async () => [])
  requests.assignCase = vi.fn(async () => detail)
  requests.answerAlternative = vi.fn(async () => ({ estado: 'ACEPTADA' }))
  requests.withdrawAlternative = vi.fn(async () => ({ estado: 'RETIRADA' }))
  const wrapper = mount(CaseDetailPanel, {
    props: { caseId: 1, isCoordinator, displayMode },
    global: { plugins: [pinia] },
  })
  return { wrapper, requests }
}

afterEach(() => vi.restoreAllMocks())

describe('CaseDetailPanel', () => {
  it('muestra un error al cargar el detalle', async () => {
    const { wrapper } = mountPanel({ error: new Error('Fallo de detalle') })
    await flushPromises()

    expect(wrapper.get('[role="alert"]').text()).toContain('Fallo de detalle')
  })

  it.each([
    ['CERRADA', 'Caso cerrado'],
    ['CANCELADA', 'Solicitud cancelada'],
  ])('muestra %s en solo lectura', async (state, notice) => {
    const { wrapper } = mountPanel({ detail: makeDetail(state, []) })
    await flushPromises()

    expect(wrapper.text()).toContain(notice)
    expect(wrapper.text()).toContain('solo lectura')
    expect(wrapper.get('.case-terminal-status').element.closest('header')).not.toBeNull()
    expect(wrapper.find('.alert-success, .alert-danger').exists()).toBe(false)
    expect(wrapper.text()).not.toContain('Acciones disponibles')
  })

  it('recarga el detalle y emite updated después de una acción', async () => {
    const { wrapper, requests } = mountPanel()
    await flushPromises()

    const takeButton = wrapper.findAll('button').find(
      (button) => button.text() === 'Tomar caso',
    )
    await takeButton.trigger('click')
    await flushPromises()

    expect(requests.performAction).toHaveBeenCalledWith(1, 'TOMAR', { version: 1 })
    expect(requests.loadCase).toHaveBeenCalledTimes(2)
    expect(wrapper.emitted('updated')).toHaveLength(1)
  })

  it('mantiene tres columnas en pantalla completa y abre la asignación en modal', async () => {
    const detail = makeDetail('EN_REVISION', [
      'PEDIR_ACLARACION',
      'REGISTRAR_GESTION',
      'ESPERA_INSCRIPCION',
      'CERRAR',
      'PROPONER_ALTERNATIVA',
    ])
    detail.responsable_id = 2
    detail.responsable = { id: 2, nombre: 'Coordinación Uno' }
    const { wrapper } = mountPanel({ detail })
    await flushPromises()

    expect(wrapper.get('.case-workspace-coordinator').element.children).toHaveLength(3)
    expect(wrapper.get('.case-actions-card').element.parentElement)
      .toBe(wrapper.get('.case-actions-column').element)
    expect(wrapper.find('.case-action-execution-card').exists()).toBe(false)
    expect(wrapper.find('.case-assignment-card').exists()).toBe(false)

    const transferButton = wrapper.findAll('button').find(
      (button) => button.text() === 'Transferir',
    )
    await transferButton.trigger('click')
    expect(wrapper.get('.case-assignment-modal').text()).toContain(
      'Asignar o transferir este caso',
    )

    const actionButton = wrapper.findAll('.case-actions-card button').find(
      (button) => button.text() === 'Pedir aclaración',
    )
    await actionButton.trigger('click')
    expect(wrapper.get('.case-action-execution-card').text()).toContain(
      'Comentario visible para el estudiante',
    )
    expect(wrapper.get('.case-workspace-coordinator').element.children).toHaveLength(3)
  })

  it('enfoca solicitud, horario y constructor al preparar una alternativa en pantalla completa', async () => {
    const detail = makeDetail('EN_REVISION', ['PROPONER_ALTERNATIVA'])
    const { wrapper } = mountPanel({ detail })
    await flushPromises()

    const alternativeButton = wrapper.findAll('.case-actions-card button').find(
      (button) => button.text() === 'Proponer alternativa',
    )
    await alternativeButton.trigger('click')
    await flushPromises()

    expect(wrapper.get('.case-workspace-coordinator').classes())
      .toContain('case-workspace-alternative')
    expect(wrapper.get('.case-detail-panel').classes())
      .toContain('case-detail-panel-alternative-focus')
    expect(wrapper.get('.alternative-request-summary').text()).toContain(
      'Explicación extensa del caso.',
    )
    expect(wrapper.get('.alternative-request-summary').text()).toContain('NRC 9001')
    expect(wrapper.find('.case-actions-card').exists()).toBe(false)
    expect(wrapper.find('.requested-section-card').exists()).toBe(false)
    expect(wrapper.find('.case-history').exists()).toBe(false)
    expect(wrapper.find('.case-expedient-column').exists()).toBe(false)
    expect(wrapper.find('.case-bottom-column').exists()).toBe(false)
    expect(wrapper.get('.case-action-execution-card').text()).toContain('Preparar alternativa')
    expect(wrapper.get('.alternative-builder-scroll').attributes('aria-label'))
      .toContain('selección de secciones')
    expect(wrapper.get('.alternative-builder-footer').text())
      .toContain('Explicación visible para el estudiante')
  })

  it('reutiliza el resumen, horario y constructor enfocados al preparar una alternativa en split', async () => {
    const detail = makeDetail('EN_REVISION', ['PROPONER_ALTERNATIVA'])
    const { wrapper } = mountPanel({ detail, displayMode: 'split' })
    await flushPromises()

    const alternativeButton = wrapper.findAll('.case-actions-card button').find(
      (button) => button.text() === 'Proponer alternativa',
    )
    await alternativeButton.trigger('click')
    await flushPromises()

    const workspace = wrapper.get('.case-workspace-coordinator')
    const scheduleColumn = wrapper.get('.case-schedule-column')
    const actionsColumn = wrapper.get('.case-actions-column')
    const actionExecution = wrapper.get('.case-action-execution-card')

    expect(workspace.classes()).toContain('case-workspace-alternative')
    expect(wrapper.get('.case-detail-panel').classes())
      .toContain('case-detail-panel-alternative-focus')
    expect(wrapper.get('.alternative-request-summary').text()).toContain(
      'Explicación extensa del caso.',
    )
    expect(wrapper.get('.alternative-request-summary').text()).toContain('NRC 9001')
    expect(actionExecution.element.parentElement).toBe(actionsColumn.element)
    expect(scheduleColumn.text()).toContain('Horario del estudiante')
    expect(wrapper.find('.case-actions-card').exists()).toBe(false)
    expect(wrapper.find('.case-expedient-column').exists()).toBe(false)
    expect(wrapper.find('.case-bottom-column').exists()).toBe(false)
    expect(wrapper.find('.requested-section-card').exists()).toBe(false)
    expect(wrapper.find('.case-history').exists()).toBe(false)
  })

  it('pone el acordeón de acciones sobre el historial únicamente en vista split', async () => {
    const detail = makeDetail('EN_REVISION', ['PEDIR_ACLARACION'])
    const { wrapper } = mountPanel({ detail, displayMode: 'split' })
    await flushPromises()

    const actions = wrapper.get('.case-actions-card')
    const actionsSummary = actions.get('summary')
    const expedient = wrapper.get('.case-expedient-column')
    const expedientChildren = [...expedient.element.children]
    expect(actionsSummary.text()).toBe('Acciones')
    expect(actionsSummary.classes()).toEqual(expect.arrayContaining(['card-header', 'fw-semibold']))
    expect(wrapper.get('.case-history summary').classes())
      .toEqual(expect.arrayContaining(['card-header', 'fw-semibold']))
    expect(wrapper.get('.case-actions-card').element.parentElement).toBe(expedient.element)
    expect(expedientChildren.indexOf(wrapper.get('.case-actions-card').element))
      .toBeLessThan(expedientChildren.indexOf(wrapper.get('.case-history').element))
    expect(actions.element.open).toBe(true)
    expect(wrapper.text()).not.toContain('Colapsar')
    expect(wrapper.text()).not.toContain('Mostrar')
    expect(actions.text()).toContain('Pedir aclaración')

    actions.element.open = false
    await actions.trigger('toggle')
    expect(actions.element.open).toBe(false)

    actions.element.open = true
    await actions.trigger('toggle')
    expect(actions.element.open).toBe(true)
  })

  it('muestra la sección solicitada con cupos y capacidad física', async () => {
    const { wrapper } = mountPanel()
    await flushPromises()

    expect(wrapper.text()).toContain('NRC 9001')
    expect(wrapper.findAll('.section-capacity-grid dd').map((node) => node.text())).toEqual([
      '-2',
      '22',
      '20',
      '30',
    ])
    expect(wrapper.text()).not.toContain('Preferencia, no inscripción')
  })

  it('oculta capacidad física al estudiante y mueve cancelar al final', async () => {
    const detail = makeDetail('EN_REVISION', ['CANCELAR'])
    const { wrapper } = mountPanel({ detail, isCoordinator: false })
    await flushPromises()

    expect(wrapper.text()).not.toContain('Capacidad física')
    expect(wrapper.text()).not.toContain('sin superar la capacidad física')
    expect(wrapper.text()).not.toContain('FUENTE_PRUEBA')
    expect(wrapper.find('.case-actions-column').exists()).toBe(false)
    const cancelSection = wrapper.get('.cancel-request-section')
    expect(cancelSection.get('button').text()).toBe('Cancelar solicitud')
    await cancelSection.get('button').trigger('click')
    expect(cancelSection.get('form').text()).toContain('Motivo de cancelación')
  })

  it('destaca la aclaración pendiente antes de la solicitud original', async () => {
    const detail = makeDetail('ESPERA_ESTUDIANTE', [
      'RESPONDER_ACLARACION',
      'CANCELAR',
    ])
    detail.accion_pendiente = 'ESTUDIANTE_ACLARAR'
    detail.contexto_accion_pendiente = {
      id: 9,
      tipo: 'ACLARACION_SOLICITADA',
      detalle: 'Confirma cuándo aprobaste la materia prerrequisito.',
      visibilidad: 'ESTUDIANTE',
      creado_en: '2026-11-01T14:30:00Z',
      autor: { nombre: 'Coordinación Uno' },
    }
    const { wrapper } = mountPanel({ detail, isCoordinator: false })
    await flushPromises()

    const pendingCard = wrapper.get('.pending-action-card')
    expect(pendingCard.text()).toContain('Coordinación necesita información adicional')
    expect(pendingCard.text()).toContain(
      'Confirma cuándo aprobaste la materia prerrequisito.',
    )
    expect(wrapper.text().indexOf('Coordinación necesita información adicional')).toBeLessThan(
      wrapper.text().indexOf('Solicitud'),
    )

    await pendingCard.get('button').trigger('click')
    expect(pendingCard.get('form').text()).toContain('Respuesta para coordinación')
  })

  it('identifica el contexto interno únicamente para coordinación', async () => {
    const detail = makeDetail('ESPERA_GESTION', ['REGISTRAR_GESTION'])
    detail.accion_pendiente = 'COORDINACION_GESTIONAR'
    detail.contexto_accion_pendiente = {
      id: 10,
      tipo: 'GESTION_REGISTRADA',
      detalle: 'Se consultó el caso con Registro.',
      visibilidad: 'INTERNA',
      creado_en: '2026-11-01T15:00:00Z',
      autor: { nombre: 'Coordinación Uno' },
    }
    const { wrapper } = mountPanel({ detail, isCoordinator: true })
    await flushPromises()

    expect(wrapper.get('.pending-action-card').text()).toContain('Gestión interna pendiente')
    expect(wrapper.get('.pending-action-card').text()).toContain('Interno')
  })

  it('envía la respuesta del estudiante al intento de inscripción', async () => {
    const detail = makeDetail('ESPERA_INSCRIPCION', [
      'REPORTAR_INSCRIPCION_LOGRADA',
      'REPORTAR_PROBLEMA_INSCRIPCION',
    ])
    detail.accion_pendiente = 'ESTUDIANTE_INSCRIBIR'
    detail.contexto_accion_pendiente = {
      id: 11,
      tipo: 'ESPERA_INSCRIPCION',
      detalle: 'Intenta inscribirte nuevamente.',
      visibilidad: 'ESTUDIANTE',
      creado_en: '2026-11-01T15:30:00Z',
      autor: { nombre: 'Coordinación Uno' },
    }
    const { wrapper, requests } = mountPanel({ detail, isCoordinator: false })
    await flushPromises()

    const successButton = wrapper.findAll('button').find(
      (button) => button.text().includes('Logré inscribirme'),
    )
    await successButton.trigger('click')
    await flushPromises()
    await wrapper.get('form').trigger('submit')
    await flushPromises()

    expect(requests.performAction).toHaveBeenCalledWith(
      1,
      'REPORTAR_INSCRIPCION_LOGRADA',
      { version: 1, detalle: '', resultado: 'LOGRADA' },
    )
  })

  it('muestra la alternativa pendiente antes de la solicitud original', async () => {
    const detail = makeDetail('ESPERA_ESTUDIANTE', ['CANCELAR'])
    detail.accion_pendiente = 'ESTUDIANTE_RESPONDER_ALTERNATIVA'
    detail.contexto_accion_pendiente = {
      id: 12,
      tipo: 'ALTERNATIVA_PROPUESTA',
      detalle: 'Se propuso una combinación ligada.',
      visibilidad: 'ESTUDIANTE',
      creado_en: '2026-11-04T16:00:00Z',
      autor: { nombre: 'Coordinación Uno' },
    }
    const alternatives = [{
      id: 30,
      tipo: 'MISMO_CURSO',
      estado: 'PENDIENTE',
      explicacion: 'Teoría y ejercicio ligados.',
      requiere_gestion_previa: false,
      advertencias: [],
      fuente_contexto: 'DEMO_SINTETICO',
      corte_contexto_en: '2026-11-04T15:00:00Z',
      cobertura_contexto: 'COMPLETA',
      respuesta_estudiante: null,
      creado_en: '2026-11-04T16:00:00Z',
      proponente: { nombre: 'Coordinación Uno' },
      componentes: [{
        seccion_id: 101,
        seccion: {
          curso: { codigo: 'CMP-D130' },
          nrc: '91021',
          componente: 'TEORIA',
          cupos_disponibles: 1,
          liga_nrc: null,
          liga_rel: null,
        },
      }],
    }]
    const { wrapper } = mountPanel({
      detail,
      alternatives,
      isCoordinator: false,
    })
    await flushPromises()

    expect(wrapper.text()).toContain('Revisa la alternativa propuesta')
    expect(wrapper.text()).toContain('La aceptación no confirma una inscripción')
    expect(wrapper.text().indexOf('Alternativas')).toBeLessThan(
      wrapper.text().indexOf('Solicitud'),
    )
  })

  it('limita las alternativas numerosas únicamente en pantalla completa', async () => {
    const detail = makeDetail('ESPERA_ESTUDIANTE', ['CANCELAR'])
    const baseAlternative = {
      tipo: 'MISMO_CURSO',
      estado: 'PENDIENTE',
      explicacion: 'Alternativa completa.',
      requiere_gestion_previa: false,
      advertencias: [],
      fuente_contexto: 'DEMO_SINTETICO',
      corte_contexto_en: '2026-11-04T15:00:00Z',
      cobertura_contexto: 'COMPLETA',
      respuesta_estudiante: null,
      creado_en: '2026-11-04T16:00:00Z',
      proponente: { nombre: 'Coordinación Uno' },
      componentes: [],
    }
    const alternatives = [30, 31, 32].map((id) => ({ ...baseAlternative, id }))
    const { wrapper } = mountPanel({ detail, alternatives, isCoordinator: false })
    await flushPromises()

    expect(wrapper.get('.case-alternatives-list').classes())
      .toContain('case-alternatives-list-limited')
    expect(wrapper.get('.case-alternatives-list').attributes('aria-label'))
      .toContain('3 alternativas')
    expect(wrapper.text()).toContain('3 propuestas')
  })
})
