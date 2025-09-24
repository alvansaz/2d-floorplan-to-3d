<script setup>
import { ref } from 'vue'
import ThreeViewer from './components/ThreeViewer.vue'

const file = ref(null)
const processing = ref(false)
const debugImg = ref('')
const linesImg = ref('')
const mergedImg = ref('')
const responseJson = ref(null)
const error = ref('')

const onFileChange = (e) => {
  file.value = e.target.files?.[0] || null
}

const upload = async () => {
  error.value = ''
  responseJson.value = null
  debugImg.value = ''
  linesImg.value = ''
  mergedImg.value = ''
  if (!file.value) { error.value = 'Please select an image.'; return }
  processing.value = true
  try {
    const form = new FormData()
    form.append('file', file.value)
    const res = await fetch('http://127.0.0.1:8000/api/process', { method: 'POST', body: form })
    if (!res.ok) throw new Error(`HTTP ${res.status}`)
    const data = await res.json()
    responseJson.value = data
    debugImg.value = data?.debug?.edges_png_base64 || ''
    linesImg.value = data?.debug?.lines_overlay_png_base64 || ''
    mergedImg.value = data?.debug?.merged_overlay_png_base64 || ''
  } catch (e) {
    error.value = String(e)
  } finally {
    processing.value = false
  }
}
</script>

<template>
  <div class="container">
    <h1>Floorplan to 3D (MVP)</h1>
    <div style="margin: 12px 0;">
      <input type="file" accept="image/*" @change="onFileChange" />
      <button :disabled="processing" @click="upload">{{ processing ? 'Processing...' : 'Process' }}</button>
    </div>
    <p v-if="error" style="color:crimson">{{ error }}</p>

    <div v-if="responseJson?.walls?.length" style="margin: 16px 0;">
      <h3>3D View</h3>
      <ThreeViewer :walls="responseJson.walls" :scale="responseJson.scale" />
    </div>

    <div v-if="debugImg" style="margin-top: 12px;">
      <h3>Edges Preview</h3>
      <img :src="debugImg" alt="Edges preview" style="max-width: 100%; border:1px solid #ccc;" />
    </div>

    <div v-if="linesImg" style="margin-top: 12px;">
      <h3>Detected Lines Overlay</h3>
      <img :src="linesImg" alt="Lines overlay" style="max-width: 100%; border:1px solid #ccc;" />
    </div>

    <div v-if="mergedImg" style="margin-top: 12px;">
      <h3>Merged Walls Overlay</h3>
      <img :src="mergedImg" alt="Merged overlay" style="max-width: 100%; border:1px solid #ccc;" />
    </div>

    <div v-if="responseJson" style="margin-top: 12px;">
      <h3>Raw Response</h3>
      <pre style="max-height: 300px; overflow:auto; background:#111; color:#0f0; padding:8px;">{{ JSON.stringify(responseJson, null, 2) }}</pre>
    </div>
  </div>
</template>

<style scoped>
.container { max-width: 1100px; margin: 0 auto; padding: 20px; }
button { margin-left: 8px; }
</style>
