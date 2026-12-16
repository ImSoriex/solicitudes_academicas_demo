import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { api } from '../api'
import CourseSearchSelect from '../components/CourseSearchSelect.vue'
import {
  showConfirmAlert,
  showSuccessAlert,
  showTextInputConfirmAlert,
} from '../services/alerts'
import TeamView from './TeamView.vue'

vi.mock('../services/alerts', () => ({
  showConfirmAlert: vi.fn(async () => ({ isConfirmed: true })),
  showErrorAlert: vi.fn(async () => undefined),
  showSuccessAlert: vi.fn(async () => undefined),
  showTextInputConfirmAlert: vi.fn(async () => ({
    isConfirmed: true,
    value: 'Terminó el apoyo temporal.',
  })),
}))

const unit = { id: 10, codigo: 'CMP', nombre: 'Computación' }
const coordinator = {
  id: 20,
  nombre: 'Coordinación Demo',
  email: 'coordinacion@example.com',
  es_coordinador_titular: true,
}
const candidate = {
  id: 30,
  nombre: 'Apoyo Demo',
  email: 'apoyo@example.com',
  tiene_delegacion_activa: false,
}
const permissions = [
  { codigo: 'VER_CASOS', nombre: 'Ver casos', descripcion: 'Consultar casos.' },
  { codigo: 'TOMAR_CASO', nombre: 'Tomar casos', descripcion: 'Tomar casos libres.' },
]
const courses = [
  { id: 100, codigo: 'CMP-1', nombre: 'Programación' },
  { id: 101, codigo: 'CMP-2', nombre: 'Estructuras' },
]

function mockApi({ cases = [], delegations = [], plan = null, previewMovements = [] } = {}) {
  vi.spyOn(api, 'get').mockImplementation(async (url) => {
    if (url === '/coordinacion/unidades') return { data: [unit] }
    if (url === '/coordinacion/delegaciones/potestades') return { data: permissions }
    if (url === '/coordinacion/delegaciones') {
      return {
        data: delegations.map((delegation) => ({
          ...delegation,
          permisos: [...delegation.permisos],
        })),
      }
    }
    if (url === '/coordinacion/delegaciones/candidatos') return { data: [candidate] }
    if (url === '/coordinacion/solicitudes') {
      return {
        data: {
          items: cases,
          page: 1,
          page_size: 100,
          total: cases.length,
          pages: cases.length ? 1 : 0,
        },
      }
    }
    if (url === '/coordinacion/unidades/10/distribucion') {
      return {
        data: {
          unidad: unit,
          participantes: [
            coordinator,
            { ...candidate, es_coordinador_titular: false },
          ],
          cursos: courses,
          plan,
        },
      }
    }
    throw new Error(`GET inesperado: ${url}`)
  })
  vi.spyOn(api, 'post').mockImplementation(async (url, payload = {}) => {
    if (url === '/coordinacion/unidades/10/distribucion/previsualizacion') {
      const excluded = new Set(payload.excluir_solicitud_ids || [])
      const movements = previewMovements.filter(
        (movement) => !excluded.has(movement.solicitud_id),
      )
      return {
        data: {
          alcance_aplicacion: 'SOLO_NUEVAS',
          casos_abiertos: 5,
          casos_considerados: movements.length,
          casos_sin_cambio: 0,
          casos_excluidos: excluded.size,
          casos_protegidos_omitidos: 0,
          movimientos: movements,
        },
      }
    }
    return { data: { casos_desasignados: 0 } }
  })
  vi.spyOn(api, 'put').mockResolvedValue({
    data: {
      plan: { casos_reasignados: 0, casos_considerados: 0 },
    },
  })
}

afterEach(() => {
  vi.clearAllMocks()
  vi.restoreAllMocks()
  window.localStorage.clear()
})

describe('TeamView', () => {
  it('crea una delegación con la potestad mínima y las seleccionadas', async () => {
    mockApi()
    const wrapper = mount(TeamView)
    await flushPromises()

    expect(wrapper.find('#team-transfer-guide-title').exists()).toBe(false)
    const helpButton = wrapper.findAll('button').find(
      (button) => button.text().includes('Cómo transferir solicitudes'),
    )
    await helpButton.trigger('click')
    expect(wrapper.get('#team-transfer-guide-title').text()).toBe('Cómo transferir solicitudes')
    expect(wrapper.text()).toContain('Asignar o transferir este caso')

    const addButton = wrapper.findAll('button').find(
      (button) => button.text() === 'Añadir colaborador',
    )
    await addButton.trigger('click')
    await wrapper.get('#team-assistant').setValue('30')
    const takePermission = wrapper.findAll('input[type="checkbox"]').find(
      (input) => input.element.value === 'TOMAR_CASO',
    )
    await takePermission.setValue(true)
    await wrapper.get('.team-access-form form').trigger('submit')
    await flushPromises()

    expect(api.post).toHaveBeenCalledWith('/coordinacion/delegaciones', {
      unidad_id: 10,
      asistente_id: 30,
      permisos: ['VER_CASOS', 'TOMAR_CASO'],
    })
    expect(showSuccessAlert).toHaveBeenCalledWith(
      'Colaborador añadido',
      'La colaboración quedó habilitada para esta unidad.',
    )
  })

  it('distingue visualmente editar acceso de añadir colaborador', async () => {
    const active = {
      id: 40,
      unidad_id: 10,
      asistente_id: 30,
      activa: true,
      permisos: ['VER_CASOS'],
      asistente: candidate,
    }
    mockApi({ delegations: [active] })
    const wrapper = mount(TeamView)
    await flushPromises()

    const editButton = wrapper.findAll('button').find(
      (button) => button.text() === 'Editar acceso',
    )
    await editButton.trigger('click')

    expect(wrapper.get('.team-access-edit').text()).toContain('Editar acceso — Apoyo Demo')
    expect(wrapper.get('.team-access-edit').text()).toContain('Potestades')
    expect(wrapper.find('#team-assistant').exists()).toBe(false)
  })

  it('guarda la eliminación de una potestad y la conserva al reabrir', async () => {
    const active = {
      id: 40,
      unidad_id: 10,
      asistente_id: 30,
      activa: true,
      permisos: ['VER_CASOS', 'TOMAR_CASO'],
      asistente: candidate,
    }
    mockApi({ delegations: [active] })
    api.put.mockImplementation(async (url, payload) => {
      if (url === '/coordinacion/delegaciones/40') {
        active.permisos = [...payload.permisos]
        return { data: { ...active } }
      }
      return { data: {} }
    })
    const wrapper = mount(TeamView)
    await flushPromises()

    const editButton = wrapper.findAll('button').find(
      (button) => button.text() === 'Editar acceso',
    )
    await editButton.trigger('click')
    const takePermission = wrapper.findAll('input[type="checkbox"]').find(
      (input) => input.element.value === 'TOMAR_CASO',
    )
    await takePermission.setValue(false)

    expect(wrapper.find('.modal-header .btn-close').exists()).toBe(false)
    expect(wrapper.get('.modal-footer .team-access-cancel').text()).toBe('Cancelar')
    expect(wrapper.get('.modal-footer .team-access-save').text()).toBe('Guardar cambios')
    await wrapper.get('#team-access-form').trigger('submit')
    await flushPromises()

    expect(api.put).toHaveBeenCalledWith('/coordinacion/delegaciones/40', {
      permisos: ['VER_CASOS'],
    })
    const assistantCard = wrapper.findAll('.team-member').find(
      (member) => member.text().includes('Apoyo Demo'),
    )
    expect(assistantCard.text()).not.toContain('Tomar casos')

    const reopenButton = wrapper.findAll('button').find(
      (button) => button.text() === 'Editar acceso',
    )
    await reopenButton.trigger('click')
    const reopenedTakePermission = wrapper.findAll('input[type="checkbox"]').find(
      (input) => input.element.value === 'TOMAR_CASO',
    )
    expect(reopenedTakePermission.element.checked).toBe(false)
  })

  it('guarda un reparto 50/50 con una materia específica', async () => {
    mockApi()
    const wrapper = mount(TeamView)
    await flushPromises()

    await wrapper.get('#share-20').setValue('50')
    await wrapper.get('#share-30').setValue('50')
    const addCourse = wrapper.findAll('button').find(
      (button) => button.text() === 'Añadir materia',
    )
    await addCourse.trigger('click')
    wrapper.findComponent(CourseSearchSelect).vm.$emit('update:modelValue', 100)
    await wrapper.vm.$nextTick()
    await wrapper.get('select[aria-label="Responsable de materia"]').setValue('30')
    const previewButton = wrapper.findAll('button').find(
      (button) => button.text() === 'Revisar distribución',
    )
    await previewButton.trigger('click')
    await flushPromises()
    await vi.waitFor(() => {
      expect(wrapper.find('.distribution-preview').exists()).toBe(true)
    })
    const saveButton = wrapper.findAll('button').find(
      (button) => button.text() === 'Guardar y aplicar',
    )
    expect(saveButton.attributes('disabled')).toBeUndefined()
    await saveButton.trigger('click')
    await flushPromises()

    expect(showConfirmAlert).toHaveBeenCalled()

    expect(api.put).toHaveBeenCalledWith(
      '/coordinacion/unidades/10/distribucion',
      {
        reglas: [
          { responsable_id: 20, curso_id: null, porcentaje: 50 },
          { responsable_id: 30, curso_id: null, porcentaje: 50 },
          { responsable_id: 30, curso_id: 100, porcentaje: 100 },
        ],
        alcance_aplicacion: 'SOLO_NUEVAS',
        incluir_protegidas: false,
        excluir_solicitud_ids: [],
      },
    )
  })

  it('mantiene visible una exclusión y permite incluirla nuevamente', async () => {
    const movement = {
      solicitud_id: 70,
      codigo_publico: 'SIM-REQ-070',
      curso_id: 100,
      curso_codigo: 'CMP-1',
      estado: 'EN_REVISION',
      responsable_actual_id: null,
      responsable_actual_nombre: null,
      responsable_propuesto_id: 30,
      responsable_propuesto_nombre: 'Apoyo Demo',
      protegida: false,
    }
    mockApi({ previewMovements: [movement] })
    const wrapper = mount(TeamView)
    await flushPromises()

    const previewButton = wrapper.findAll('button').find(
      (button) => button.text() === 'Revisar distribución',
    )
    await previewButton.trigger('click')
    await flushPromises()
    await vi.waitFor(() => {
      expect(wrapper.find('.distribution-preview').exists()).toBe(true)
    })

    const excludeButton = wrapper.findAll('button').find(
      (button) => button.text() === 'Excluir',
    )
    await excludeButton.trigger('click')
    await flushPromises()

    expect(wrapper.text()).toContain('Sin cambio · excluido')
    const includeButton = wrapper.findAll('button').find(
      (button) => button.text() === 'Incluir',
    )
    expect(includeButton.exists()).toBe(true)
  })

  it('explica y confirma la revocación auditable', async () => {
    const active = {
      id: 40,
      unidad_id: 10,
      asistente_id: 30,
      activa: true,
      permisos: ['VER_CASOS'],
      asistente: candidate,
    }
    mockApi({ delegations: [active] })
    const wrapper = mount(TeamView)
    await flushPromises()

    const revokeButton = wrapper.findAll('button').find(
      (button) => button.text() === 'Revocar',
    )
    await revokeButton.trigger('click')
    await flushPromises()

    expect(showTextInputConfirmAlert).toHaveBeenCalledWith(expect.objectContaining({
      title: 'Revocar acceso de Apoyo Demo',
    }))
    expect(api.post).toHaveBeenCalledWith(
      '/coordinacion/delegaciones/40/revocacion',
      { motivo: 'Terminó el apoyo temporal.' },
    )
  })
})
