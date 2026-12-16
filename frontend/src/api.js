import axios from 'axios'

export const api = axios.create({
  baseURL: '/api',
  headers: {
    'Content-Type': 'application/json',
  },
  withCredentials: true,
})

api.interceptors.response.use(
  (response) => response,
  (error) => {
    const detail = error.response?.data?.detail
    let message = 'No se pudo completar la operación'
    if (typeof detail === 'string') {
      message = detail
    } else if (detail?.mensaje) {
      const errors = Array.isArray(detail.errores) ? `: ${detail.errores.join(' ')}` : ''
      message = `${detail.mensaje}${errors}`
    } else if (Array.isArray(detail)) {
      message = detail.map((item) => item.msg).filter(Boolean).join(' ') || message
    }
    const appError = new Error(message)
    appError.status = error.response?.status
    return Promise.reject(appError)
  },
)
