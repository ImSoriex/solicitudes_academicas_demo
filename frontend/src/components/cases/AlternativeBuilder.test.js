import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { useCatalogStore } from '../../stores/catalog'
import { useRequestsStore } from '../../stores/requests'
import CourseSearchSelect from '../CourseSearchSelect.vue'
import AlternativeBuilder from './AlternativeBuilder.vue'

const caseItem = {
  id: 7,
  version: 4,
  curso_id: 10,
  periodo_id: 20,
}

const sections = [
  {
    id: 101,
    periodo_id: 20,
    curso_id: 10,
    nrc: '91021',
    componente: 'TEORIA',
    curso: { codigo: 'CMP-D130', nombre: 'Curso solicitado' },
    capacidad_fisica: 30,
    cupo_publicado: 20,
    inscritos: 19,
    cupos_disponibles: 1,
    liga_nrc: 'T',
    liga_rel: 'E',
    fuente: 'DEMO_SINTETICO',
    consultado_en: '2026-11-04T15:00:00Z',
    horarios: [
      { dia_semana: 1, hora_inicio: '10:00:00', hora_fin: '11:25:00' },
    ],
  },
  {
    id: 102,
    periodo_id: 20,
    curso_id: 10,
    nrc: '91023',
    componente: 'EJERCICIO',
    curso: { codigo: 'CMP-D130', nombre: 'Curso solicitado' },
    capacidad_fisica: 30,
    cupo_publicado: 20,
    inscritos: 16,
    cupos_disponibles: 4,
    liga_nrc: 'E',
    liga_rel: 'T',
    fuente: 'DEMO_SINTETICO',
    consultado_en: '2026-11-04T15:00:00Z',
    horarios: [
      { dia_semana: 3, hora_inicio: '10:00:00', hora_fin: '11:25:00' },
    ],
  },
]

function mountBuilder(previewResult, academicContext = null) {
  const pinia = createPinia()
  setActivePinia(pinia)
  const catalog = useCatalogStore()
  catalog.loaded = true
  catalog.courses = [
    { id: 10, codigo: 'CMP-D130', nombre: 'Curso solicitado' },
    { id: 11, codigo: 'CMP-D210', nombre: 'Otro curso' },
  ]
  catalog.sections = [
    ...sections.map((section) => ({ ...section })),
    {
      ...sections[0],
      id: 201,
      curso_id: 11,
      nrc: '92001',
      liga_nrc: null,
      liga_rel: null,
    },
  ]
  const requests = useRequestsStore()
  requests.previewAlternative = vi.fn(async () => previewResult)
  requests.publishAlternative = vi.fn(async () => ({ id: 30 }))
  const wrapper = mount(AlternativeBuilder, {
    props: { caseItem, academicContext },
    global: { plugins: [pinia] },
  })
  return { wrapper, requests }
}

afterEach(() => vi.restoreAllMocks())

describe('AlternativeBuilder', () => {
  it('previsualiza y publica exactamente la combinación revisada', async () => {
    const preview = {
      valida: true,
      errores: [],
      advertencias: ['NRC 91021 se cruza con otra clase.'],
      fuente_contexto: 'DEMO_SINTETICO',
      corte_contexto_en: '2026-11-04T15:00:00Z',
      cobertura_contexto: 'COMPLETA',
      requiere_confirmacion_datos: false,
      secciones: sections,
    }
    const { wrapper, requests } = mountBuilder(preview)
    await flushPromises()

    expect(wrapper.get('.alternative-builder-header').text()).toContain('Preparar alternativa')
    expect(wrapper.get('.alternative-builder-scroll').text()).toContain(
      'Secciones que forman la alternativa',
    )
    expect(wrapper.get('.alternative-builder-footer').text()).toContain(
      'Explicación visible para el estudiante',
    )
    expect(wrapper.text()).toContain('lunes · 10:00–11:25')
    expect(wrapper.text()).toContain('miércoles · 10:00–11:25')

    const checkboxes = wrapper.findAll('.alternative-section-option input[type="checkbox"]')
    await checkboxes[0].setValue(true)
    await checkboxes[1].setValue(true)
    await wrapper.get('textarea').setValue(
      'Esta combinación ligada puede resolver la solicitud.',
    )
    await wrapper.get('form').trigger('submit')
    await flushPromises()

    const expectedPayload = {
      version: 4,
      tipo: 'MISMO_CURSO',
      seccion_ids: [101, 102],
      explicacion: 'Esta combinación ligada puede resolver la solicitud.',
      requiere_gestion_previa: false,
      confirmo_datos_obsoletos: false,
    }
    expect(requests.previewAlternative).toHaveBeenCalledWith(7, expectedPayload)
    expect(wrapper.text()).toContain('La combinación es publicable')
    expect(wrapper.text()).toContain('Advertencias no bloqueantes')
    expect(wrapper.text()).toContain('DEMO_SINTETICO')
    expect(wrapper.text()).toContain('Combinación revisada')

    const publishButton = wrapper.findAll('button').find(
      (button) => button.text().includes('Publicar al estudiante'),
    )
    expect(publishButton.attributes('disabled')).toBeUndefined()
    await publishButton.trigger('click')
    await flushPromises()

    expect(requests.publishAlternative).toHaveBeenCalledWith(7, expectedPayload)
    expect(wrapper.emitted('published')).toEqual([[{ id: 30 }]])
  })

  it('bloquea la revisión mientras falte completar una ligadura', async () => {
    const { wrapper, requests } = mountBuilder({
      valida: false,
      errores: ['Falta el código de ligadura E.'],
      advertencias: [],
      fuente_contexto: null,
      corte_contexto_en: null,
      cobertura_contexto: 'SIN_DATOS',
      requiere_confirmacion_datos: false,
      secciones: [sections[0]],
    })
    await flushPromises()
    await wrapper.find('.alternative-section-option input[type="checkbox"]').setValue(true)
    await wrapper.get('textarea').setValue(
      'Esta explicación tiene la longitud necesaria.',
    )
    await wrapper.get('form').trigger('submit')
    await flushPromises()

    expect(wrapper.text()).toContain('Completa la ligadura requerida: E.')
    expect(requests.previewAlternative).not.toHaveBeenCalled()
    const reviewButton = wrapper.findAll('button').find(
      (button) => button.text().includes('Revisar alternativa'),
    )
    expect(reviewButton.attributes('disabled')).toBeDefined()
    const publishButton = wrapper.findAll('button').find(
      (button) => button.text().includes('Publicar al estudiante'),
    )
    expect(publishButton.attributes('disabled')).toBeDefined()
  })

  it('permite revisar una sola sección cuando el curso no tiene ligaduras', async () => {
    const preview = {
      valida: true,
      errores: [],
      advertencias: [],
      fuente_contexto: 'DEMO_SINTETICO',
      corte_contexto_en: '2026-11-04T15:00:00Z',
      cobertura_contexto: 'COMPLETA',
      requiere_confirmacion_datos: false,
      secciones: [],
    }
    const { wrapper, requests } = mountBuilder(preview)
    await flushPromises()

    await wrapper.get('select').setValue('OTRO_CURSO')
    await flushPromises()
    wrapper.findComponent(CourseSearchSelect).vm.$emit('update:modelValue', 11)
    await flushPromises()

    const option = wrapper.get('.alternative-section-option')
    expect(option.text()).not.toContain('Liga')
    expect(option.text()).not.toContain('requiere')
    await option.get('input[type="checkbox"]').setValue(true)
    await wrapper.get('textarea').setValue(
      'Una sección independiente resuelve esta solicitud.',
    )

    const reviewButton = wrapper.findAll('button').find(
      (button) => button.text().includes('Revisar alternativa'),
    )
    expect(reviewButton.attributes('disabled')).toBeUndefined()
    await wrapper.get('form').trigger('submit')
    await flushPromises()

    expect(requests.previewAlternative).toHaveBeenCalledWith(
      7,
      expect.objectContaining({ seccion_ids: [201] }),
    )
  })

  it('detecta cruces, filtra secciones y emite la previsualización al pasar el cursor', async () => {
    const academicContext = {
      inscripciones: [{
        id: 1,
        seccion: {
          curso: { codigo: 'CMP-1002', nombre: 'Materia inscrita' },
          horarios: [{
            dia_semana: 1,
            hora_inicio: '10:30:00',
            hora_fin: '11:30:00',
          }],
        },
      }],
    }
    const { wrapper } = mountBuilder(null, academicContext)
    await flushPromises()

    expect(wrapper.emitted('schedule-range-change').at(-1)[0]).toEqual([
      expect.objectContaining({ id: 101 }),
      expect.objectContaining({ id: 102 }),
    ])
    const firstOption = wrapper.findAll('.alternative-section-option')[0]
    expect(firstOption.text()).toContain('Cruce: CMP-1002')
    await firstOption.trigger('mouseenter')
    await flushPromises()
    expect(wrapper.emitted('preview-change').at(-1)[0]).toEqual([
      expect.objectContaining({ id: 101 }),
    ])
    await firstOption.get('input[type="checkbox"]').setValue(true)
    expect(wrapper.get('.alternative-selection-summary').text()).toContain('NRC 91021')

    await wrapper.get('.alternative-section-search input').setValue('miércoles')
    expect(wrapper.findAll('.alternative-section-option')).toHaveLength(1)
    expect(wrapper.get('.alternative-section-option').text()).toContain('NRC 91023')
    expect(wrapper.get('.alternative-selection-summary').text()).toContain('NRC 91021')
    await wrapper.get('.alternative-section-search input').setValue('')

    const conflictFilter = wrapper.findAll(
      '.alternative-quick-filters input[type="checkbox"]',
    )[1]
    await conflictFilter.setValue(true)
    expect(wrapper.findAll('.alternative-section-option')).toHaveLength(1)
    expect(wrapper.get('.alternative-section-option').text()).toContain('NRC 91023')
  })

  it('exige confirmar una verificación manual cuando los datos son obsoletos', async () => {
    const { wrapper, requests } = mountBuilder({
      valida: true,
      errores: [],
      advertencias: ['La antigüedad de los datos académicos supera 72 horas.'],
      fuente_contexto: 'BANNER',
      corte_contexto_en: '2026-11-01T15:00:00Z',
      cobertura_contexto: 'COMPLETA',
      requiere_confirmacion_datos: true,
      secciones: sections,
    })
    await flushPromises()
    const sectionCheckboxes = wrapper.findAll(
      '.alternative-section-option input[type="checkbox"]',
    )
    await sectionCheckboxes[0].setValue(true)
    await sectionCheckboxes[1].setValue(true)
    await wrapper.get('textarea').setValue(
      'Esta combinación ligada puede resolver la solicitud.',
    )
    await wrapper.get('form').trigger('submit')
    await flushPromises()

    const publishButton = wrapper.findAll('button').find(
      (button) => button.text().includes('Publicar al estudiante'),
    )
    expect(publishButton.attributes('disabled')).toBeDefined()
    const confirmation = wrapper.get('.alternative-stale-confirmation input[type="checkbox"]')
    await confirmation.setValue(true)
    expect(publishButton.attributes('disabled')).toBeUndefined()
    await publishButton.trigger('click')
    await flushPromises()

    expect(requests.publishAlternative).toHaveBeenCalledWith(
      7,
      expect.objectContaining({ confirmo_datos_obsoletos: true }),
    )
  })

  it('activa gestión previa cuando no hay cupo publicado pero sí margen físico', async () => {
    const preview = {
      valida: true,
      errores: [],
      advertencias: [],
      fuente_contexto: 'DEMO_SINTETICO',
      corte_contexto_en: '2026-11-04T15:00:00Z',
      cobertura_contexto: 'COMPLETA',
      requiere_confirmacion_datos: false,
      secciones: sections,
    }
    const { wrapper, requests } = mountBuilder(preview)
    await flushPromises()
    const catalog = useCatalogStore()
    catalog.sections[0].cupos_disponibles = 0
    catalog.sections[0].inscritos = 20
    await flushPromises()

    const firstSection = wrapper.findAll('.alternative-section-option')[0]
    await firstSection.get('input[type="checkbox"]').setValue(true)
    await wrapper.findAll('.alternative-section-option')[1]
      .get('input[type="checkbox"]')
      .setValue(true)
    await wrapper.get('textarea').setValue(
      'Esta sección requiere ampliar primero el cupo publicado.',
    )
    await flushPromises()

    expect(wrapper.text()).not.toContain('Se activó automáticamente la gestión previa')
    const managementCheckbox = wrapper.findAll('input[type="checkbox"]').at(-1)
    expect(managementCheckbox.element.checked).toBe(true)
    expect(managementCheckbox.attributes('disabled')).toBeDefined()
    await wrapper.get('form').trigger('submit')
    await flushPromises()
    expect(requests.previewAlternative).toHaveBeenCalledWith(
      7,
      expect.objectContaining({ requiere_gestion_previa: true }),
    )
  })

  it('advierte cuando no hay cupo ni margen sin sustituir el criterio humano', async () => {
    const { wrapper, requests } = mountBuilder(null)
    await flushPromises()
    const catalog = useCatalogStore()
    catalog.sections[0].capacidad_fisica = 20
    catalog.sections[0].cupo_publicado = 20
    catalog.sections[0].inscritos = 20
    catalog.sections[0].cupos_disponibles = 0
    await flushPromises()

    const firstSection = wrapper.findAll('.alternative-section-option')[0]
    await firstSection.get('input[type="checkbox"]').setValue(true)
    await wrapper.findAll('.alternative-section-option')[1]
      .get('input[type="checkbox"]')
      .setValue(true)
    await wrapper.get('textarea').setValue(
      'Esta combinación no debería poder enviarse a revisión.',
    )
    await flushPromises()

    expect(wrapper.text()).not.toContain('sin cupos y sin margen para ampliar la oferta')
    const reviewButton = wrapper.findAll('button').find(
      (button) => button.text().includes('Revisar alternativa'),
    )
    expect(reviewButton.attributes('disabled')).toBeUndefined()
    const managementCheckbox = wrapper.findAll('input[type="checkbox"]').at(-1)
    expect(managementCheckbox.element.checked).toBe(false)
    expect(managementCheckbox.attributes('disabled')).toBeUndefined()
    await wrapper.get('form').trigger('submit')
    await flushPromises()
    expect(requests.previewAlternative).toHaveBeenCalledWith(
      7,
      expect.objectContaining({ requiere_gestion_previa: false }),
    )
  })
})
