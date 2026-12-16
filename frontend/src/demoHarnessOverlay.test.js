import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { afterEach, describe, expect, it, vi } from 'vitest'

const overlayScript = readFileSync(
  resolve(process.cwd(), '../backend/app/demo/harness_web/overlay.js'),
  'utf8',
)

const requestCase = {
  id: 7,
  codigo_publico: 'SOL-DEMO-7',
  estado: 'ESPERA_INSCRIPCION',
  alternativa_inscripcion_id: null,
  acciones_disponibles: [
    'REPORTAR_INSCRIPCION_LOGRADA',
    'REPORTAR_PROBLEMA_INSCRIPCION',
    'CANCELAR',
  ],
  curso: { id: 4, codigo: 'CMP-1002', nombre: 'Programación' },
  secciones_preferidas: [
    {
      id: 10,
      nrc: 'SYN-12010',
      componente: 'TEORIA',
      horarios: [
        { dia_semana: 1, hora_inicio: '10:00:00', hora_fin: '11:25:00' },
      ],
    },
  ],
}

const schedule = {
  estado_cobertura: 'COMPLETA',
  antiguedad_horas: 0,
  inscripciones: [
    {
      es_activa: true,
      seccion: {
        id: 30,
        nrc: 'SYN-13001',
        componente: 'TEORIA',
        curso: { codigo: 'CMP-3005', nombre: 'Estructuras de datos' },
        horarios: [
          { dia_semana: 2, hora_inicio: '08:30:00', hora_fin: '09:55:00' },
        ],
      },
    },
  ],
}

function jsonResponse(payload) {
  return {
    ok: true,
    status: 200,
    json: async () => payload,
  }
}

afterEach(() => {
  document.getElementById('solicitudes-demo-harness')?.remove()
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

describe('demo harness overlay', () => {
  it('usa el curso del caso, dibuja el mini horario y no cierra tras el intento', async () => {
    const fetchMock = vi.fn(async (input) => {
      const url = new URL(String(input))
      if (url.pathname === '/api/auth/me') {
        return jsonResponse({ es_estudiante: true })
      }
      if (url.pathname === '/api/solicitudes') {
        return jsonResponse([requestCase])
      }
      if (url.pathname === '/api/solicitudes/7') {
        return jsonResponse(requestCase)
      }
      if (url.pathname === '/api/solicitudes/7/alternativas') {
        return jsonResponse([])
      }
      if (url.pathname === '/api/demo-harness/solicitudes/7/horario') {
        return jsonResponse(schedule)
      }
      if (url.pathname === '/api/demo-harness/solicitudes/7/intento-inscripcion') {
        return jsonResponse(schedule)
      }
      throw new Error(`Ruta inesperada: ${url.pathname}`)
    })
    vi.stubGlobal('fetch', fetchMock)

    window.eval(overlayScript)
    const root = document.getElementById('solicitudes-demo-harness').shadowRoot
    const launcher = root.querySelector('[data-launcher]')
    await vi.waitFor(() => expect(launcher.hidden).toBe(false))
    launcher.click()

    await vi.waitFor(() => {
      expect(root.querySelector('[data-target-list]').textContent).toContain(
        'CMP-1002 — Programación',
      )
    })
    expect(root.querySelector('[data-target-list]').textContent).not.toContain(
      'Nombre no disponible',
    )
    expect(root.querySelector('[data-schedule-grid]').textContent).toContain('CMP-3005')
    expect(root.querySelector('[data-schedule-legend]').textContent).toContain(
      'Estructuras de datos',
    )

    root.querySelector('[data-attempt]').click()
    await vi.waitFor(() => {
      expect(root.querySelector('[data-result-title]').textContent).toBe(
        'El simulador aceptó la inscripción',
      )
    })
    expect(root.querySelector('[data-result]').textContent).toContain(
      'pulsa “Logré inscribirme”',
    )
    expect(root.querySelector('[data-attempt]').hidden).toBe(true)

    const calledPaths = fetchMock.mock.calls.map(([input]) => new URL(String(input)).pathname)
    expect(calledPaths).toContain(
      '/api/demo-harness/solicitudes/7/intento-inscripcion',
    )
    expect(calledPaths).not.toContain('/api/solicitudes/7/resultado-inscripcion')
  })
})
