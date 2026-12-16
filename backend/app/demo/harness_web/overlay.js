(() => {
  const hostId = 'solicitudes-demo-harness'
  if (document.getElementById(hostId)) return

  const host = document.createElement('div')
  host.id = hostId
  host.style.position = 'fixed'
  host.style.inset = '0'
  host.style.zIndex = '2147483647'
  host.style.pointerEvents = 'none'
  document.documentElement.append(host)

  const root = host.attachShadow({ mode: 'open' })
  root.innerHTML = `
    <style>
      :host { color-scheme: light; }
      * { box-sizing: border-box; }
      [hidden] { display: none !important; }
      button, select { font: inherit; }

      .launcher {
        position: fixed;
        right: 16px;
        bottom: 16px;
        width: 48px;
        height: 48px;
        display: grid;
        place-items: center;
        padding: 0;
        border: 2px solid #fff;
        border-radius: 50%;
        background: #8a4b08;
        color: #fff;
        box-shadow: 0 5px 18px rgba(25, 35, 45, .32);
        cursor: pointer;
        pointer-events: auto;
      }
      .launcher:hover { background: #693805; transform: translateY(-1px); }
      .launcher:focus-visible { outline: 3px solid #f4b44a; outline-offset: 2px; }
      .launcher svg { width: 25px; height: 25px; }

      .panel {
        position: fixed;
        right: 16px;
        bottom: 76px;
        width: min(360px, calc(100vw - 24px));
        max-height: min(600px, calc(100vh - 96px));
        overflow: hidden;
        border: 2px solid #8a4b08;
        border-radius: 12px;
        background: #fff;
        color: #17212b;
        font: 14px/1.45 system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
        box-shadow: 0 12px 38px rgba(25, 35, 45, .32);
        pointer-events: auto;
      }
      .header {
        display: flex;
        align-items: flex-start;
        justify-content: space-between;
        gap: 10px;
        padding: 11px 12px;
        border-bottom: 1px solid #efc17f;
        background: #fff4df;
      }
      .eyebrow {
        margin: 0 0 2px;
        color: #8a4b08;
        font-size: 11px;
        font-weight: 700;
        letter-spacing: .08em;
        text-transform: uppercase;
      }
      .header h1 { margin: 0; font-size: 17px; line-height: 1.25; }
      .header p:not(.eyebrow) { margin: 3px 0 0; color: #6b4218; font-size: 12px; }
      .close {
        flex: 0 0 auto;
        width: 28px;
        height: 28px;
        border: 1px solid #b46c1b;
        border-radius: 7px;
        background: #fff;
        color: #5d3104;
        cursor: pointer;
      }
      .body {
        max-height: min(520px, calc(100vh - 164px));
        overflow-y: auto;
        padding: 11px;
      }
      .status {
        margin: 0 0 9px;
        padding: 8px 9px;
        border-radius: 7px;
        background: #edf2f6;
        color: #34495b;
        font-size: 13px;
      }
      .status[data-kind="error"] { background: #fce7e7; color: #8d1c1c; }
      .status[data-kind="success"] { background: #e5f5eb; color: #17643a; }
      .field { display: block; margin-bottom: 9px; }
      .field > span, .section-title {
        display: block;
        margin: 0 0 5px;
        color: #52606d;
        font-size: 11px;
        font-weight: 700;
        letter-spacing: .04em;
        text-transform: uppercase;
      }
      select {
        width: 100%;
        padding: 7px 8px;
        border: 1px solid #9aa8b3;
        border-radius: 7px;
        background: #fff;
        color: #17212b;
      }
      .card {
        margin-bottom: 9px;
        padding: 9px;
        border: 1px solid #d7dfe5;
        border-radius: 8px;
        background: #fff;
      }
      .target-list, .result-list, .schedule-legend { margin: 0; padding: 0; list-style: none; }
      .target-item + .target-item {
        margin-top: 7px;
        padding-top: 7px;
        border-top: 1px solid #e5eaee;
      }
      .course { display: block; font-weight: 700; }
      .meta { display: block; margin-top: 2px; color: #52606d; font-size: 12px; }
      .muted, .footnote { margin: 6px 0 0; color: #6b7780; font-size: 12px; }
      .mini-timetable {
        display: grid;
        gap: 2px;
        grid-template-columns: 30px repeat(var(--day-count, 5), minmax(0, 1fr));
        margin-top: 7px;
      }
      .timetable-corner, .timetable-day {
        color: #52606d;
        font-size: 11px;
        font-weight: 700;
        text-align: center;
      }
      .timetable-axis, .timetable-column {
        height: 210px;
        position: relative;
      }
      .timetable-axis { border-right: 1px solid #c9d2d9; }
      .timetable-axis span {
        color: #65737e;
        font-size: 10px;
        position: absolute;
        right: 3px;
        transform: translateY(-50%);
      }
      .timetable-column {
        background: repeating-linear-gradient(
          to bottom,
          #f8fafb 0,
          #f8fafb calc(var(--hour-height, 30px) - 1px),
          #dfe6eb var(--hour-height, 30px)
        );
        border: 1px solid #dfe6eb;
        border-radius: 4px;
        overflow: hidden;
      }
      .timetable-event {
        background: #d9ecf7;
        border-left: 3px solid #0b5c89;
        border-radius: 3px;
        color: #12394f;
        font-size: 10px;
        left: 1px;
        line-height: 1.1;
        min-height: 18px;
        overflow: hidden;
        padding: 2px;
        position: absolute;
        right: 1px;
      }
      .timetable-event[data-tone="1"] { background: #e9e2f7; border-left-color: #6741a5; color: #3c2466; }
      .timetable-event[data-tone="2"] { background: #e4f3e8; border-left-color: #237a43; color: #184e2d; }
      .timetable-event[data-tone="3"] { background: #fff0d6; border-left-color: #a76008; color: #633b08; }
      .timetable-event strong, .timetable-event span { display: block; }
      .schedule-legend { display: grid; gap: 5px; margin-top: 8px; }
      .schedule-legend li {
        border-left: 3px solid #0b5c89;
        color: #34495b;
        font-size: 12px;
        padding-left: 6px;
      }
      .schedule-legend li[data-tone="1"] { border-left-color: #6741a5; }
      .schedule-legend li[data-tone="2"] { border-left-color: #237a43; }
      .schedule-legend li[data-tone="3"] { border-left-color: #a76008; }
      .schedule-legend strong { color: #17212b; }
      .result { margin-bottom: 9px; padding: 9px; border-radius: 8px; }
      .result[data-kind="error"] { border: 2px solid #b42318; background: #fff0ee; color: #7a1610; }
      .result[data-kind="success"] { border: 2px solid #1d7a45; background: #ecf8f0; color: #145c34; }
      .result h2 { margin: 0 0 4px; font-size: 14px; }
      .result-list { padding-left: 16px; list-style: disc; }
      .actions { display: grid; gap: 7px; }
      .button {
        width: 100%;
        padding: 9px 10px;
        border: 0;
        border-radius: 8px;
        font-weight: 700;
        cursor: pointer;
      }
      .button:disabled { cursor: wait; opacity: .6; }
      .primary { background: #0b5c89; color: #fff; }
      .danger { background: #a1261c; color: #fff; }
      .secondary { border: 1px solid #9aa8b3; background: #fff; color: #263642; }

      @media (max-width: 520px) {
        .launcher { right: 10px; bottom: 10px; }
        .panel {
          right: 8px;
          bottom: 68px;
          width: calc(100vw - 16px);
          max-height: calc(100vh - 82px);
        }
        .body { max-height: calc(100vh - 150px); }
      }
    </style>

    <button
      type="button"
      class="launcher"
      data-launcher
      aria-label="Abrir herramienta externa de inscripción"
      aria-expanded="false"
      title="Simulador externo de inscripción"
      hidden
    >
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
        <rect x="3" y="5" width="18" height="16" rx="2"></rect>
        <path d="M7 3v4M17 3v4M3 9h18"></path>
        <path d="M12 12v6M9 15h6"></path>
      </svg>
    </button>

    <section class="panel" data-panel aria-label="Simulador externo de inscripción" hidden>
      <header class="header">
        <div>
          <p class="eyebrow">Solo para pruebas</p>
          <h1>Inscripción demo</h1>
          <p>Herramienta externa; no forma parte del prototipo.</p>
        </div>
        <button type="button" class="close" data-close aria-label="Cerrar panel">×</button>
      </header>
      <div class="body">
        <p class="status" data-status aria-live="polite">Consultando tu sesión…</p>

        <label class="field" data-case-field hidden>
          <span>Solicitud</span>
          <select data-case-select></select>
        </label>

        <section class="card" data-target-card hidden>
          <p class="section-title">Sección por inscribir</p>
          <ul class="target-list" data-target-list></ul>
        </section>

        <section class="card" data-schedule-card hidden>
          <p class="section-title">Mi horario actual</p>
          <div class="mini-timetable" data-schedule-grid></div>
          <ul class="schedule-legend" data-schedule-legend></ul>
          <p class="muted" data-schedule-empty hidden>No hay inscripciones activas para este periodo.</p>
          <p class="footnote" data-schedule-note></p>
        </section>

        <section class="result" data-result hidden aria-live="assertive">
          <h2 data-result-title></h2>
          <ul class="result-list" data-result-list></ul>
        </section>

        <div class="actions">
          <button type="button" class="button primary" data-attempt hidden>
            Intentar inscripción en el simulador
          </button>
          <button type="button" class="button danger" data-notify hidden>
            Notificar que el problema continúa
          </button>
          <button type="button" class="button secondary" data-refresh>
            Actualizar datos
          </button>
        </div>
      </div>
    </section>
  `

  const elements = {
    launcher: root.querySelector('[data-launcher]'),
    panel: root.querySelector('[data-panel]'),
    close: root.querySelector('[data-close]'),
    status: root.querySelector('[data-status]'),
    caseField: root.querySelector('[data-case-field]'),
    caseSelect: root.querySelector('[data-case-select]'),
    targetCard: root.querySelector('[data-target-card]'),
    targetList: root.querySelector('[data-target-list]'),
    scheduleCard: root.querySelector('[data-schedule-card]'),
    scheduleGrid: root.querySelector('[data-schedule-grid]'),
    scheduleLegend: root.querySelector('[data-schedule-legend]'),
    scheduleEmpty: root.querySelector('[data-schedule-empty]'),
    scheduleNote: root.querySelector('[data-schedule-note]'),
    result: root.querySelector('[data-result]'),
    resultTitle: root.querySelector('[data-result-title]'),
    resultList: root.querySelector('[data-result-list]'),
    attempt: root.querySelector('[data-attempt]'),
    notify: root.querySelector('[data-notify]'),
    refresh: root.querySelector('[data-refresh]'),
  }

  const state = {
    cases: [],
    current: null,
    alternatives: [],
    failedCaseId: null,
    failureReasons: [],
    successfulCaseId: null,
    busy: false,
  }

  const dayNames = {
    1: 'Lun',
    2: 'Mar',
    3: 'Mié',
    4: 'Jue',
    5: 'Vie',
    6: 'Sáb',
    7: 'Dom',
  }

  let sessionRetryTimer = null

  function setStatus(message, kind = 'neutral') {
    elements.status.textContent = message
    elements.status.dataset.kind = kind
  }

  function setBusy(value) {
    state.busy = value
    elements.attempt.disabled = value
    elements.notify.disabled = value
    elements.refresh.disabled = value
    elements.caseSelect.disabled = value
  }

  function extractMessages(detail) {
    if (!detail) return ['No se recibió información adicional.']
    if (typeof detail === 'string') return [detail]
    if (Array.isArray(detail)) {
      return detail.map((item) => item?.msg || String(item)).filter(Boolean)
    }

    const messages = []
    for (const key of ['mensaje', 'message']) {
      if (typeof detail[key] === 'string') messages.push(detail[key])
    }
    for (const key of ['razones', 'errores']) {
      if (Array.isArray(detail[key])) messages.push(...detail[key].map(String))
    }
    return [...new Set(messages.length ? messages : [JSON.stringify(detail)])]
  }

  async function api(path, options = {}) {
    const response = await fetch(new URL(path, window.location.origin), {
      credentials: 'include',
      ...options,
      headers: {
        Accept: 'application/json',
        ...(options.body ? { 'Content-Type': 'application/json' } : {}),
        ...(options.headers || {}),
      },
    })
    const payload = await response.json().catch(() => null)
    if (!response.ok) {
      const error = new Error(extractMessages(payload?.detail)[0])
      error.status = response.status
      error.detail = payload?.detail
      throw error
    }
    return payload
  }

  function formatTime(value) {
    return typeof value === 'string' ? value.slice(0, 5) : '--:--'
  }

  function timeToMinutes(value) {
    if (typeof value !== 'string') return null
    const [hours, minutes] = value.split(':').map(Number)
    if (!Number.isFinite(hours) || !Number.isFinite(minutes)) return null
    return (hours * 60) + minutes
  }

  function formatBlocks(blocks = []) {
    if (!blocks.length) return 'Horario no disponible'
    return blocks
      .map((block) => (
        `${dayNames[block.dia_semana] || `Día ${block.dia_semana}`} `
        + `${formatTime(block.hora_inicio)}–${formatTime(block.hora_fin)}`
      ))
      .join(' · ')
  }

  function appendSection(list, section, className, fallbackCourse = null) {
    const item = document.createElement('li')
    item.className = className
    const course = document.createElement('span')
    course.className = 'course'
    const courseData = section.curso || fallbackCourse
    course.textContent = (
      `${courseData?.codigo || 'Curso no identificado'} — `
      + `${courseData?.nombre || 'Nombre no disponible'}`
    )
    const meta = document.createElement('span')
    meta.className = 'meta'
    meta.textContent = (
      `${section.componente || 'Componente'} · NRC ${section.nrc} · `
      + formatBlocks(section.horarios)
    )
    item.append(course, meta)
    list.append(item)
  }

  function showResult(title, messages, kind) {
    elements.result.hidden = false
    elements.result.dataset.kind = kind
    elements.resultTitle.textContent = title
    elements.resultList.replaceChildren()
    for (const message of messages) {
      const item = document.createElement('li')
      item.textContent = message
      elements.resultList.append(item)
    }
  }

  function clearResult() {
    elements.result.hidden = true
    elements.resultList.replaceChildren()
  }

  function activeTargetSections() {
    const alternative = state.alternatives.find(
      (item) => item.id === state.current?.alternativa_inscripcion_id,
    )
    if (alternative) return alternative.componentes.map((item) => item.seccion)
    return state.current?.secciones_preferidas || []
  }

  function renderTarget() {
    elements.targetList.replaceChildren()
    const sections = activeTargetSections()
    elements.targetCard.hidden = sections.length === 0
    for (const section of sections) {
      appendSection(elements.targetList, section, 'target-item', state.current?.curso)
    }
  }

  function renderSchedule(schedule) {
    const enrollments = (schedule?.inscripciones || []).filter(
      (item) => item.es_activa,
    )
    const events = enrollments.flatMap((enrollment, enrollmentIndex) => (
      (enrollment.seccion.horarios || []).map((block) => ({
        block,
        enrollment,
        enrollmentIndex,
        start: timeToMinutes(block.hora_inicio),
        end: timeToMinutes(block.hora_fin),
      }))
    )).filter((event) => (
      event.start !== null && event.end !== null && event.end > event.start
    ))

    elements.scheduleGrid.replaceChildren()
    elements.scheduleLegend.replaceChildren()
    elements.scheduleCard.hidden = false
    elements.scheduleGrid.hidden = events.length === 0
    elements.scheduleLegend.hidden = enrollments.length === 0
    elements.scheduleEmpty.hidden = enrollments.length > 0 && events.length > 0
    elements.scheduleEmpty.textContent = enrollments.length
      ? 'Las inscripciones activas no tienen bloques de horario disponibles.'
      : 'No hay inscripciones activas para este periodo.'

    if (events.length) {
      const visibleDays = [1, 2, 3, 4, 5]
      for (const weekendDay of [6, 7]) {
        if (events.some((event) => event.block.dia_semana === weekendDay)) {
          visibleDays.push(weekendDay)
        }
      }
      let firstMinute = Math.floor(Math.min(...events.map((item) => item.start)) / 60) * 60
      let lastMinute = Math.ceil(Math.max(...events.map((item) => item.end)) / 60) * 60
      firstMinute = Math.max(0, firstMinute - 60)
      lastMinute = Math.min(24 * 60, lastMinute + 60)
      if (lastMinute - firstMinute < 360) {
        const missing = 360 - (lastMinute - firstMinute)
        firstMinute = Math.max(0, firstMinute - Math.floor(missing / 2))
        lastMinute = Math.min(24 * 60, firstMinute + 360)
      }
      const range = lastMinute - firstMinute
      elements.scheduleGrid.style.setProperty('--day-count', String(visibleDays.length))
      elements.scheduleGrid.style.setProperty('--hour-height', `${210 / (range / 60)}px`)

      const corner = document.createElement('span')
      corner.className = 'timetable-corner'
      corner.textContent = 'Hora'
      elements.scheduleGrid.append(corner)
      for (const day of visibleDays) {
        const heading = document.createElement('span')
        heading.className = 'timetable-day'
        heading.textContent = dayNames[day]
        elements.scheduleGrid.append(heading)
      }

      const axis = document.createElement('div')
      axis.className = 'timetable-axis'
      for (let minute = firstMinute; minute <= lastMinute; minute += 120) {
        const label = document.createElement('span')
        label.textContent = `${String(Math.floor(minute / 60)).padStart(2, '0')}:00`
        label.style.top = `${((minute - firstMinute) / range) * 100}%`
        axis.append(label)
      }
      elements.scheduleGrid.append(axis)

      for (const day of visibleDays) {
        const column = document.createElement('div')
        column.className = 'timetable-column'
        for (const event of events.filter((item) => item.block.dia_semana === day)) {
          const section = event.enrollment.seccion
          const block = event.block
          const entry = document.createElement('div')
          entry.className = 'timetable-event'
          entry.dataset.tone = String(event.enrollmentIndex % 4)
          entry.style.top = `${((event.start - firstMinute) / range) * 100}%`
          entry.style.height = `${((event.end - event.start) / range) * 100}%`
          entry.title = (
            `${section.curso.codigo} — ${section.curso.nombre} · `
            + `${formatTime(block.hora_inicio)}–${formatTime(block.hora_fin)}`
          )
          const code = document.createElement('strong')
          code.textContent = section.curso.codigo
          const time = document.createElement('span')
          time.textContent = formatTime(block.hora_inicio)
          entry.append(code, time)
          column.append(entry)
        }
        elements.scheduleGrid.append(column)
      }
    }

    for (const [index, enrollment] of enrollments.entries()) {
      const section = enrollment.seccion
      const item = document.createElement('li')
      item.dataset.tone = String(index % 4)
      const course = document.createElement('strong')
      course.textContent = `${section.curso.codigo} · NRC ${section.nrc}`
      const detail = document.createTextNode(
        ` — ${section.curso.nombre}. ${formatBlocks(section.horarios)}`,
      )
      item.append(course, detail)
      elements.scheduleLegend.append(item)
    }
    const coverage = schedule?.estado_cobertura || 'SIN_DATOS'
    const age = schedule?.antiguedad_horas
    elements.scheduleNote.textContent = (
      `Cobertura: ${coverage}`
      + (typeof age === 'number' ? ` · actualización hace ${age} h` : '')
    )
  }

  function renderActions() {
    const available = state.current?.acciones_disponibles || []
    const canAttempt = available.includes('REPORTAR_INSCRIPCION_LOGRADA')
    const simulatorAccepted = state.successfulCaseId === state.current?.id
    elements.attempt.hidden = !canAttempt || simulatorAccepted
    elements.notify.hidden = !(
      canAttempt
      && state.failedCaseId === state.current?.id
    )

    if (canAttempt && simulatorAccepted) {
      setStatus(
        'El simulador aceptó la inscripción. Confirma el resultado dentro de tu solicitud.',
        'success',
      )
    } else if (canAttempt) {
      setStatus('La solicitud está esperando un intento de inscripción.')
    } else if (state.current?.estado === 'CERRADA') {
      setStatus('Esta solicitud ya está cerrada.', 'success')
    } else {
      setStatus('La solicitud aún no está esperando un intento de inscripción.')
    }
  }

  async function loadSelectedCase({ preserveResult = false } = {}) {
    const caseId = Number(elements.caseSelect.value)
    if (!caseId || state.busy) return
    if (!preserveResult) clearResult()
    setBusy(true)
    setStatus('Consultando la solicitud y el horario…')
    try {
      const [requestCase, alternatives, schedule] = await Promise.all([
        api(`/api/solicitudes/${caseId}`),
        api(`/api/solicitudes/${caseId}/alternativas`),
        api(`/api/demo-harness/solicitudes/${caseId}/horario`),
      ])
      state.current = requestCase
      state.alternatives = alternatives
      renderTarget()
      renderSchedule(schedule)
      renderActions()
    } catch (error) {
      setStatus(extractMessages(error.detail || error.message).join(' '), 'error')
    } finally {
      setBusy(false)
    }
  }

  async function loadHarness() {
    if (state.busy) return
    setBusy(true)
    clearResult()
    setStatus('Comprobando tu sesión…')
    try {
      const user = await api('/api/auth/me')
      if (!user.es_estudiante) {
        throw new Error('La herramienta solo está disponible para estudiantes demo.')
      }

      const previousId = Number(elements.caseSelect.value)
      state.cases = await api('/api/solicitudes')
      if (!state.cases.length) {
        elements.caseField.hidden = true
        elements.targetCard.hidden = true
        elements.scheduleCard.hidden = true
        elements.attempt.hidden = true
        elements.notify.hidden = true
        setStatus('Esta cuenta todavía no tiene solicitudes.')
        return
      }

      elements.caseSelect.replaceChildren()
      for (const requestCase of state.cases) {
        const option = document.createElement('option')
        option.value = String(requestCase.id)
        option.textContent = (
          `${requestCase.codigo_publico} · ${requestCase.curso.codigo} · `
          + requestCase.estado
        )
        elements.caseSelect.append(option)
      }
      const preferred = (
        state.cases.find((item) => item.id === previousId)
        || state.cases.find((item) => (
          item.acciones_disponibles.includes('REPORTAR_INSCRIPCION_LOGRADA')
        ))
      )
      elements.caseSelect.value = String(preferred?.id || state.cases[0].id)
      elements.caseField.hidden = false
    } catch (error) {
      elements.attempt.hidden = true
      elements.notify.hidden = true
      setStatus(extractMessages(error.detail || error.message).join(' '), 'error')
      return
    } finally {
      setBusy(false)
    }

    await loadSelectedCase()
  }

  async function attemptRegistration() {
    if (!state.current || state.busy) return
    setBusy(true)
    clearResult()
    setStatus('Verificando cupos, ligaduras y horario…')
    try {
      const schedule = await api(
        `/api/demo-harness/solicitudes/${state.current.id}/intento-inscripcion`,
        { method: 'POST' },
      )
      state.failedCaseId = null
      state.failureReasons = []
      state.successfulCaseId = state.current.id
      showResult(
        'El simulador aceptó la inscripción',
        [
          'La solicitud sigue abierta: esta herramienta externa no registra el resultado final.',
          'Regresa a la solicitud y pulsa “Logré inscribirme” para dejar tu declaración auditada.',
        ],
        'success',
      )
      renderSchedule(schedule)
      renderActions()
    } catch (error) {
      const messages = extractMessages(error.detail || error.message)
      const simulatorRejected = (
        error.status === 409
        && typeof error.detail === 'object'
        && (
          Array.isArray(error.detail?.razones)
          || String(error.detail?.mensaje || '').toLowerCase().includes('simulador')
        )
      )
      if (simulatorRejected) {
        state.failedCaseId = state.current.id
        state.failureReasons = messages
        state.successfulCaseId = null
        showResult('No pudiste inscribirte', messages, 'error')
        elements.notify.hidden = false
        setStatus('El caso continúa abierto; notifica a coordinación.', 'error')
      } else {
        showResult('No se pudo ejecutar el intento', messages, 'error')
        setStatus('Revisa el mensaje antes de volver a intentar.', 'error')
      }
    } finally {
      setBusy(false)
    }
  }

  async function notifyPersistentProblem() {
    if (
      !state.current
      || state.failedCaseId !== state.current.id
      || state.busy
    ) return

    setBusy(true)
    setStatus('Notificando el resultado a coordinación…')
    try {
      const latest = await api(`/api/solicitudes/${state.current.id}`)
      const reason = state.failureReasons.slice(1).join(' ')
        || state.failureReasons[0]
      const result = await api(
        `/api/solicitudes/${state.current.id}/resultado-inscripcion`,
        {
          method: 'POST',
          body: JSON.stringify({
            version: latest.version,
            resultado: 'PROBLEMA_PERSISTE',
            detalle: (
              `El simulador rechazó el intento de inscripción. ${reason || ''}`
            ).trim(),
          }),
        },
      )
      state.current = result
      state.failedCaseId = null
      state.failureReasons = []
      showResult(
        'Coordinación fue notificada',
        ['El caso permanece abierto y registra que el problema continúa.'],
        'success',
      )
      renderActions()
    } catch (error) {
      const messages = extractMessages(error.detail || error.message)
      showResult('No se pudo notificar el problema', messages, 'error')
      setStatus('El caso no cambió. Vuelve a intentarlo.', 'error')
    } finally {
      setBusy(false)
    }
  }

  async function detectStudentSession() {
    window.clearTimeout(sessionRetryTimer)
    try {
      const user = await api('/api/auth/me')
      if (user.es_estudiante) {
        elements.launcher.hidden = false
        return
      }
      elements.launcher.hidden = true
      elements.panel.hidden = true
    } catch (error) {
      if (error.status === 401) {
        sessionRetryTimer = window.setTimeout(detectStudentSession, 1500)
      }
    }
  }

  elements.launcher.addEventListener('click', () => {
    const willOpen = elements.panel.hidden
    elements.panel.hidden = !willOpen
    elements.launcher.setAttribute('aria-expanded', String(willOpen))
    if (willOpen) loadHarness()
  })
  elements.close.addEventListener('click', () => {
    elements.panel.hidden = true
    elements.launcher.setAttribute('aria-expanded', 'false')
  })
  elements.caseSelect.addEventListener('change', () => {
    state.failedCaseId = null
    state.failureReasons = []
    loadSelectedCase()
  })
  elements.attempt.addEventListener('click', attemptRegistration)
  elements.notify.addEventListener('click', notifyPersistentProblem)
  elements.refresh.addEventListener('click', loadHarness)

  detectStudentSession()
})()
