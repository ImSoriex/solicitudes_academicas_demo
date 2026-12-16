import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { api } from '../api'
import { useSessionStore } from '../stores/session'
import AnalyticsView from './AnalyticsView.vue'

const dimensions = {
  periodos: [{ id: 5, codigo: 'P-DEMO', nombre: 'Periodo demo' }],
  colegios: [{ id: 1, codigo: 'COL', nombre: 'Colegio demo' }],
  unidades: [{ id: 2, codigo: 'CMP', nombre: 'Computación', padre_id: 1 }],
  cursos: [{ id: 3, codigo: 'CMP-1', nombre: 'Curso demo', padre_id: 2 }],
  estados: ['RECIBIDA', 'CERRADA'],
  resultados: ['MATERIA_SOLICITADA'],
  fuentes: ['ESTUDIANTE'],
}

const dashboard = {
  generado_en: '2026-11-04T20:00:00Z',
  definiciones: {
    solicitudes: 'Filas de solicitud; una alternativa no crea otra solicitud.',
    estudiantes_distintos: 'Estudiantes únicos.',
    demandas_distintas: 'Combinaciones únicas estudiante–curso–periodo.',
    exitos_reportados: 'No implica verificación en Banner.',
  },
  indicadores: {
    solicitudes: 4,
    abiertas: 2,
    cerradas: 2,
    canceladas: 0,
    estudiantes_distintos: 3,
    demandas_distintas: 3,
    cursos_distintos: 1,
    exitos_reportados: 1,
    no_resueltas: 1,
    resultados_desconocidos: 0,
    desistimientos: 0,
    promedio_horas_resolucion: 18.5,
  },
  por_periodo: [],
  por_colegio: [],
  por_unidad: [],
  por_estado: [
    { clave: 'RECIBIDA', etiqueta: 'Recibida', solicitudes: 2, estudiantes_distintos: 2 },
    { clave: 'CERRADA', etiqueta: 'Cerrada', solicitudes: 2, estudiantes_distintos: 2 },
  ],
  por_resultado: [],
  por_fuente: [],
  cursos_con_mas_solicitudes: [
    {
      curso_id: 3,
      codigo: 'CMP-1',
      nombre: 'Curso demo',
      solicitudes: 4,
      estudiantes_distintos: 3,
      abiertas: 2,
      exitos_reportados: 1,
    },
  ],
}

function mockApi() {
  vi.spyOn(api, 'get').mockImplementation(async (url) => {
    if (url === '/analitica/dimensiones') return { data: dimensions }
    if (url === '/analitica/dashboard') return { data: dashboard }
    if (url === '/analitica/exportaciones') return { data: [] }
    throw new Error(`GET inesperado: ${url}`)
  })
  vi.spyOn(api, 'post').mockResolvedValue({
    data: new Blob(['zip'], { type: 'application/zip' }),
    headers: { 'content-disposition': 'attachment; filename="datos_analitica.zip"' },
  })
}

beforeEach(() => {
  setActivePinia(createPinia())
  const session = useSessionStore()
  session.user = {
    puede_ver_dashboard_global: true,
    puede_exportar_analitica: true,
    puede_exportar_auditoria: true,
    puede_ver_identidades: true,
  }
  mockApi()
  vi.stubGlobal('URL', {
    createObjectURL: vi.fn(() => 'blob:demo'),
    revokeObjectURL: vi.fn(),
  })
  vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {})
})

afterEach(() => {
  vi.restoreAllMocks()
  vi.unstubAllGlobals()
})

describe('AnalyticsView', () => {
  it('explica las unidades de análisis y aplica filtros jerárquicos', async () => {
    const wrapper = mount(AnalyticsView)
    await flushPromises()

    expect(wrapper.text()).toContain('Las alternativas no se cuentan como casos nuevos')
    expect(wrapper.text()).toContain('Demandas distintas')
    expect(wrapper.text()).toContain('No implica verificación en Banner')
    expect(wrapper.text()).toContain('CMP-1')

    await wrapper.get('#analytics-college').setValue('1')
    await wrapper.get('form').trigger('submit')
    await flushPromises()

    expect(api.get).toHaveBeenCalledWith('/analitica/dashboard', {
      params: { colegio_id: 1 },
    })
  })

  it('descarga un solo paquete granular usando el mismo universo filtrado', async () => {
    const wrapper = mount(AnalyticsView)
    await flushPromises()

    await wrapper.get('#analytics-period').setValue('5')
    await wrapper.get('#export-type').setValue('AUDITORIA')
    await wrapper.get('#include-identities').setValue(true)
    const download = wrapper.findAll('button').find(
      (button) => button.text().includes('Descargar universo filtrado'),
    )
    await download.trigger('click')
    await flushPromises()

    expect(api.post).toHaveBeenCalledWith(
      '/analitica/exportaciones',
      {
        tipo: 'AUDITORIA',
        incluir_identidades: true,
        filtros: { periodo_id: 5 },
      },
      { responseType: 'blob' },
    )
    expect(wrapper.text()).toContain('datos_analitica.zip generado y registrado')
  })
})
