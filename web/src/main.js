import { createApp } from 'vue'
import { createPinia } from 'pinia'
import ElementPlus from 'element-plus'
import zhCn from 'element-plus/es/locale/lang/zh-cn'
import 'element-plus/dist/index.css'
import './styles/main.css'
import App from './App.vue'
import router from './router'
import { ensureDownloadTicket } from './api'

const app = createApp(App)
app.use(createPinia())
app.use(router)
app.use(ElementPlus, { locale: zhCn })
app.mount('#app')

// 登录态下预热并定时刷新下载票据，避免裸 JWT 出现在 URL
if (localStorage.getItem('liteark_token')) ensureDownloadTicket().catch(() => {})
setInterval(() => {
  if (localStorage.getItem('liteark_token')) ensureDownloadTicket().catch(() => {})
}, 4 * 60 * 1000)
