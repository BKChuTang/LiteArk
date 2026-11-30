<template>
  <div class="change-page">
    <div class="change-card">
      <div class="change-brand"><BrandLogo :size="30" /><span>轻舟 <small>LiteArk</small></span></div>
      <h2>修改初始密码</h2>
      <p class="subtitle">首次登录必须修改默认密码后才能继续使用系统</p>
      <el-form ref="formRef" :model="form" :rules="rules" label-position="top" @keyup.enter="submit">
        <el-form-item label="原密码" prop="oldPassword">
          <el-input v-model="form.oldPassword" type="password" show-password :prefix-icon="Lock" />
        </el-form-item>
        <el-form-item label="新密码" prop="newPassword">
          <el-input v-model="form.newPassword" type="password" show-password :prefix-icon="Lock" placeholder="至少 6 位" />
        </el-form-item>
      </el-form>
      <el-button type="primary" class="submit-btn" :loading="loading" @click="submit">确认修改</el-button>
      <el-button link class="logout-btn" @click="doLogout">退出登录</el-button>
    </div>
  </div>
</template>

<script setup>
import { ref, reactive } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { Lock } from '@element-plus/icons-vue'
import { authApi, clearDownloadTicket, ensureDownloadTicket } from '../api'
import { useUserStore } from '../stores/user'
import BrandLogo from '../components/BrandLogo.vue'

const router = useRouter()
const store = useUserStore()
const formRef = ref()
const loading = ref(false)
const form = reactive({ oldPassword: '', newPassword: '' })
const rules = {
  oldPassword: [{ required: true, message: '请输入原密码', trigger: 'blur' }],
  newPassword: [{ required: true, min: 6, message: '至少 6 位', trigger: 'blur' }],
}

async function submit() {
  await formRef.value.validate()
  loading.value = true
  try {
    const res = await authApi.changePassword({ ...form })
    store.setLogin(res.data.token, res.data.user)
    await ensureDownloadTicket(true)
    ElMessage.success('密码已修改')
    router.replace('/files')
  } catch (e) { ElMessage.error(e.message) }
  finally { loading.value = false }
}

async function doLogout() {
  try { await authApi.logout() } catch (e) { /* 忽略 */ }
  store.logout()
  clearDownloadTicket()
  router.replace('/login')
}
</script>

<style scoped>
.change-page { min-height: 100vh; display: flex; align-items: center; justify-content: center; background: #f2f6f5; }
.change-card { width: 400px; padding: 32px; background: #fff; border-radius: 12px; box-shadow: 0 8px 30px rgba(31,78,77,.12); }
.change-brand { display: flex; align-items: center; gap: 10px; color: #1f4e4d; font-size: 18px; font-weight: 600; margin-bottom: 20px; }
.change-brand small { font-size: 12px; font-weight: 300; }
.change-card h2 { margin: 0 0 6px; font-size: 24px; }
.subtitle { margin: 0 0 24px; color: var(--la-muted); font-size: 13px; }
.submit-btn { width: 100%; }
.logout-btn { display: block; margin: 14px auto 0; }
</style>
