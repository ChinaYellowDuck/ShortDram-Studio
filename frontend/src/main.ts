import { createPinia } from 'pinia'
import { createApp } from 'vue'

import ElementPlus from 'element-plus'
import zhCn from 'element-plus/es/locale/lang/zh-cn'
import 'element-plus/dist/index.css'
import 'element-plus/theme-chalk/dark/css-vars.css'

import App from './App.vue'
import router from './router'
import { useThemeStore } from './stores/theme'
import './styles/main.css'

const app = createApp(App)

app.use(createPinia())
app.use(router)
app.use(ElementPlus, { locale: zhCn })

// 主题初始化（v1.1-3）：在挂载前同步 html.dark / data-theme / theme-color，
// 并监听系统主题变化。首屏防闪烁已由 index.html 内联脚本先行处理。
useThemeStore().init()

app.mount('#app')
