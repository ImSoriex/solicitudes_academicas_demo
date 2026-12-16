import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'
import CourseSearchSelect from '../components/CourseSearchSelect.vue'
import NewRequestView from './NewRequestView.vue'
import { showErrorAlert, showSuccessAlert } from '../services/alerts'
import { useCatalogStore } from '../stores/catalog'
import { useRequestsStore } from '../stores/requests'

vi.mock('../services/alerts', () => ({
  showErrorAlert: vi.fn(async () => undefined),
  showSuccessAlert: vi.fn(async () => undefined),
}))

async function mountView({ createError } = {}) {
  const pinia = createPinia()
  setActivePinia(pinia)
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/solicitudes/nueva', component: NewRequestView },
      { path: '/solicitudes', component: { template: '<div />' } },
      { path: '/solicitudes/:id', component: { template: '<div />' } },
    ],
  })
  await router.push('/solicitudes/nueva')
  await router.isReady()

  const catalog = useCatalogStore()
  catalog.periods = [{
    id: 1,
    codigo: 'P-1',
    nombre: 'Periodo demo',
    fecha_inicio: '2000-01-01',
    fecha_fin: '2100-12-31',
  }]
  catalog.courses = [{ id: 10, codigo: 'CMP-10', nombre: 'Curso demo' }]
  catalog.sections = [{
    id: 100,
    curso_id: 10,
    periodo_id: 1,
    nrc: '90010',
    componente: 'TEORIA',
    horarios: [
      { dia_semana: 1, hora_inicio: '08:00:00', hora_fin: '09:25:00' },
      { dia_semana: 3, hora_inicio: '08:00:00', hora_fin: '09:25:00' },
    ],
  }]
  catalog.loaded = true
  catalog.load = vi.fn(async () => undefined)

  const requests = useRequestsStore()
  requests.create = vi.fn(async () => {
    if (createError) throw createError
    return [{ id: 77, codigo_publico: 'SOL-77' }]
  })

  const wrapper = mount(NewRequestView, {
    global: { plugins: [pinia, router] },
  })
  await flushPromises()
  return { requests, router, wrapper }
}

afterEach(() => {
  vi.clearAllMocks()
})

async function selectCourse(wrapper, courseId, requestIndex = 0) {
  wrapper.findAllComponents(CourseSearchSelect)[requestIndex]
    .vm.$emit('update:modelValue', Number(courseId))
  await flushPromises()
}

describe('NewRequestView', () => {
  it('marca periodo, curso y explicación cuando faltan', async () => {
    const { wrapper, requests } = await mountView()

    await wrapper.get('form').trigger('submit')
    await flushPromises()

    expect(requests.create).not.toHaveBeenCalled()
    expect(wrapper.get('#request-period').classes()).toContain('is-invalid')
    expect(wrapper.get('.course-search-select').classes()).toContain('is-invalid')
    expect(wrapper.get('#request-explanation-1').classes()).toContain('is-invalid')
    expect(wrapper.text()).toContain('El periodo es obligatorio.')
    expect(wrapper.text()).toContain('El curso es obligatorio.')
    expect(wrapper.text()).toContain('La explicación es obligatoria.')
  })

  it('no infiere la apertura del periodo a partir de sus fechas', async () => {
    const { wrapper } = await mountView()
    const catalog = useCatalogStore()
    catalog.periods.push(
      {
        id: 2,
        codigo: 'P-ANTERIOR',
        nombre: 'Periodo anterior activo',
        fecha_inicio: '2000-01-01',
        fecha_fin: '2000-06-30',
      },
      {
        id: 3,
        codigo: 'P-FUTURO',
        nombre: 'Verano con recepción anticipada',
        fecha_inicio: '2030-05-01',
        fecha_fin: '2030-06-30',
      },
    )
    await flushPromises()

    expect(wrapper.get('#request-period option[value="2"]').attributes())
      .not.toHaveProperty('disabled')
    expect(wrapper.get('#request-period option[value="3"]').attributes())
      .not.toHaveProperty('disabled')
  })

  it('muestra éxito y abre el caso después de crear la solicitud', async () => {
    const { wrapper, requests, router } = await mountView()

    await wrapper.get('#request-period').setValue('1')
    await flushPromises()
    await selectCourse(wrapper, 10)
    expect(wrapper.text()).toContain('lunes y miércoles · 08:00–09:25')
    await wrapper.get('.request-section-option input').setValue(true)
    await wrapper.get('#request-explanation-1').setValue(
      'Necesito revisar este impedimento académico ficticio.',
    )
    await wrapper.get('form').trigger('submit')
    await flushPromises()

    expect(requests.create).toHaveBeenCalledWith({
      periodo_id: 1,
      cursos: [{
        curso_id: 10,
        seccion_preferida_ids: [100],
        explicacion: 'Necesito revisar este impedimento académico ficticio.',
      }],
    })
    expect(showSuccessAlert).toHaveBeenCalledWith(
      'Solicitud creada',
      'La solicitud se registró correctamente.',
    )
    expect(router.currentRoute.value.path).toBe('/solicitudes/77')
  })

  it.each(['LABORATORIO', 'EJERCICIO'])(
    'exige y envía la combinación completa de TEORIA y %s',
    async (linkedComponent) => {
      const { wrapper, requests } = await mountView()
      const catalog = useCatalogStore()
      catalog.sections = [
        {
          id: 100,
          curso_id: 10,
          periodo_id: 1,
          nrc: '90010',
          componente: 'TEORIA',
          liga_nrc: 'T10',
          liga_rel: 'L10',
        },
        {
          id: 101,
          curso_id: 10,
          periodo_id: 1,
          nrc: '90011',
          componente: linkedComponent,
          liga_nrc: 'L10',
          liga_rel: 'T10',
        },
      ]
      await flushPromises()

      await wrapper.get('#request-period').setValue('1')
      await selectCourse(wrapper, 10)
      await wrapper.get('#request-explanation-1').setValue(
        'Necesito revisar esta combinación ligada ficticia.',
      )
      const sectionInputs = wrapper.findAll('.request-section-option input')
      await sectionInputs[0].setValue(true)
      await wrapper.get('form').trigger('submit')
      await flushPromises()

      expect(requests.create).not.toHaveBeenCalled()
      expect(wrapper.text()).toContain('Faltan las ligaduras: L10.')

      await sectionInputs[0].setValue(false)
      await sectionInputs[1].setValue(true)
      await wrapper.get('form').trigger('submit')
      await flushPromises()

      expect(requests.create).not.toHaveBeenCalled()
      expect(wrapper.text()).toContain('Faltan las ligaduras: T10.')

      await sectionInputs[0].setValue(true)
      await wrapper.get('form').trigger('submit')
      await flushPromises()

      expect(requests.create).toHaveBeenCalledWith({
        periodo_id: 1,
        cursos: [{
          curso_id: 10,
          seccion_preferida_ids: [101, 100],
          explicacion: 'Necesito revisar esta combinación ligada ficticia.',
        }],
      })
    },
  )

  it('limpia el error de ligadura y la selección al cambiar de curso', async () => {
    const { wrapper } = await mountView()
    const catalog = useCatalogStore()
    catalog.courses.push({ id: 11, codigo: 'CMP-11', nombre: 'Otro curso' })
    catalog.sections = [
      {
        id: 100,
        curso_id: 10,
        periodo_id: 1,
        nrc: '90010',
        componente: 'TEORIA',
        liga_nrc: 'T10',
        liga_rel: 'L10',
      },
      {
        id: 101,
        curso_id: 10,
        periodo_id: 1,
        nrc: '90011',
        componente: 'LABORATORIO',
        liga_nrc: 'L10',
        liga_rel: 'T10',
      },
      {
        id: 110,
        curso_id: 11,
        periodo_id: 1,
        nrc: '90110',
        componente: 'TEORIA',
      },
    ]
    await flushPromises()

    await wrapper.get('#request-period').setValue('1')
    await selectCourse(wrapper, 10)
    await wrapper.get('#request-explanation-1').setValue(
      'Necesito revisar esta combinación ligada ficticia.',
    )
    await wrapper.findAll('.request-section-option input')[0].setValue(true)
    await wrapper.get('form').trigger('submit')
    await flushPromises()

    expect(wrapper.text()).toContain('Faltan las ligaduras: L10.')

    await selectCourse(wrapper, 11)
    await flushPromises()

    expect(wrapper.text()).not.toContain('Faltan las ligaduras')
    expect(wrapper.findAll('.request-section-option input')).toHaveLength(1)
    expect(wrapper.get('.request-section-option input').element.checked).toBe(false)
  })

  it('muestra una alerta de error si la API rechaza la creación', async () => {
    const { wrapper } = await mountView({
      createError: new Error('El periodo ya terminó.'),
    })

    await wrapper.get('#request-period').setValue('1')
    await flushPromises()
    await selectCourse(wrapper, 10)
    await wrapper.get('.request-section-option input').setValue(true)
    await wrapper.get('#request-explanation-1').setValue(
      'Necesito revisar este impedimento académico ficticio.',
    )
    await wrapper.get('form').trigger('submit')
    await flushPromises()

    expect(showErrorAlert).toHaveBeenCalledWith(
      'No se pudo crear la solicitud',
      'El periodo ya terminó.',
    )
  })

  it('busca y filtra secciones sin perder la selección y permite colapsar la tarjeta', async () => {
    const { wrapper } = await mountView()
    const catalog = useCatalogStore()
    catalog.sections.push({
      id: 101,
      curso_id: 10,
      periodo_id: 1,
      nrc: '90011',
      componente: 'EJERCICIO',
      cupos_disponibles: 14,
      cupo_publicado: 35,
      horarios: [
        { dia_semana: 2, hora_inicio: '12:00:00', hora_fin: '13:25:00' },
      ],
    })
    await flushPromises()

    await wrapper.get('#request-period').setValue('1')
    await selectCourse(wrapper, 10)
    await wrapper.findAll('.request-section-option input')[1].setValue(true)
    await wrapper.get('#request-explanation-1').setValue(
      'Necesito este ejercicio por disponibilidad de horario.',
    )

    expect(wrapper.text()).toContain('Cupos: 14/35')
    expect(wrapper.get('.request-completion-badge').text()).toBe('Completa')

    await wrapper.get('.request-section-search input').setValue('90010')
    expect(wrapper.findAll('.request-section-option')).toHaveLength(1)
    expect(wrapper.text()).toContain('90011 · Ejercicio')

    const collapseButton = wrapper.findAll('button').find(
      (button) => button.text() === 'Colapsar',
    )
    await collapseButton.trigger('click')

    expect(wrapper.find('#request-course-1').exists()).toBe(false)
    expect(wrapper.text()).toContain('CMP-10 — Curso demo')
    expect(wrapper.text()).toContain('Necesito este ejercicio por disponibilidad de horario.')
  })
})
