import { mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { describe, expect, it } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'
import LoginView from './LoginView.vue'

async function mountView() {
  const pinia = createPinia()
  setActivePinia(pinia)
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/login', component: LoginView },
      { path: '/', component: { template: '<div />' } },
    ],
  })
  await router.push('/login')
  await router.isReady()

  return mount(LoginView, {
    global: { plugins: [pinia, router] },
  })
}

describe('LoginView', () => {
  it('no precarga ni publica credenciales demostrativas', async () => {
    const wrapper = await mountView()
    const email = wrapper.get('input[type="email"]')
    const password = wrapper.get('input[type="password"]')

    expect(email.element.value).toBe('')
    expect(password.element.value).toBe('')
    expect(wrapper.text()).not.toContain('estudiante1@example.com')
    expect(wrapper.text()).not.toContain('12345678910#')
    expect(wrapper.text()).toContain(
      'Ingresa con las credenciales proporcionadas para esta sesión.',
    )
  })
})
