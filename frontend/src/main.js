import { createApp } from 'vue'
import { createPinia } from 'pinia'
import { createRouter, createWebHistory } from 'vue-router'
import App from './App.vue'
import LoginView from './views/LoginView.vue'
import NewRequestView from './views/NewRequestView.vue'
import RequestsView from './views/RequestsView.vue'
import CoordinatorView from './views/CoordinatorView.vue'
import CaseView from './views/CaseView.vue'
import TeamView from './views/TeamView.vue'
import AnalyticsView from './views/AnalyticsView.vue'
import { useSessionStore } from './stores/session'
import 'bootstrap/dist/css/bootstrap.min.css'
import '@fortawesome/fontawesome-free/css/all.min.css'
import './style.css'

const pinia = createPinia()

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/login', component: LoginView },
    { path: '/', redirect: '/solicitudes' },
    { path: '/solicitudes/nueva', component: NewRequestView, meta: { studentOnly: true } },
    { path: '/solicitudes', component: RequestsView, meta: { studentOnly: true } },
    { path: '/coordinacion', component: CoordinatorView, meta: { coordinationAccess: true } },
    { path: '/coordinacion/equipo', component: TeamView, meta: { coordinatorOnly: true } },
    { path: '/analitica', component: AnalyticsView, meta: { globalAnalytics: true } },
    { path: '/solicitudes/:id', component: CaseView },
  ],
})

router.beforeEach(async (to) => {
  const session = useSessionStore(pinia)
  await session.restore()

  if (!session.user && to.path !== '/login') {
    return '/login'
  }
  if (session.user && to.path === '/login') {
    return session.homePath
  }
  if (to.meta.studentOnly && !session.user?.es_estudiante) {
    return session.homePath
  }
  if (to.meta.coordinationAccess && !session.user?.puede_acceder_coordinacion) {
    return session.homePath
  }
  if (to.meta.coordinatorOnly && !session.user?.es_coordinador) {
    return session.homePath
  }
  if (to.meta.globalAnalytics && !session.user?.puede_ver_dashboard_global) {
    return session.homePath
  }
})

createApp(App).use(pinia).use(router).mount('#app')
