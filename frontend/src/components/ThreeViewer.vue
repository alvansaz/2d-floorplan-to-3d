<script setup>
import { onMounted, onUnmounted, ref, watch } from 'vue'
import * as THREE from 'three'
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js'

const props = defineProps({
  walls: { type: Array, default: () => [] },
  scale: { type: Object, default: null }
})

const container = ref(null)
let renderer, scene, camera, controls, wallsGroup
let animationId

function clearScene() {
  if (!scene) return
  if (wallsGroup) {
    scene.remove(wallsGroup)
    wallsGroup.traverse(obj => {
      if (obj.isMesh) {
        obj.geometry?.dispose?.()
        obj.material?.dispose?.()
      }
    })
    wallsGroup = null
  }
}

function buildWalls() {
  clearScene()
  wallsGroup = new THREE.Group()
  scene.add(wallsGroup)

  // Determine pixels_per_meter if provided; fallback to visual defaults
  const ppm = props.scale?.pixels_per_meter || null
  const defaultThickness = 5 // in pixels
  const defaultHeight = 100 // in pixels

  // Compute bounds to center the model
  let minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity
  for (const w of props.walls) {
    for (const [x, y] of w.polyline || []) {
      if (x < minX) minX = x
      if (y < minY) minY = y
      if (x > maxX) maxX = x
      if (y > maxY) maxY = y
    }
  }
  if (!isFinite(minX)) { minX = minY = 0; maxX = maxY = 0 }
  const cx = (minX + maxX) / 2
  const cy = (minY + maxY) / 2

  for (const w of props.walls) {
    const p = w.polyline || []
    if (p.length < 2) continue
    const [x1, y1] = p[0]
    const [x2, y2] = p[1]
    const dx = x2 - x1
    const dy = y2 - y1
    const length = Math.hypot(dx, dy)
    if (length < 1) continue

    const thicknessPx = ppm ? (w.thickness || 0.15) * ppm : defaultThickness
    const heightPx = ppm ? (w.height || 2.7) * ppm : defaultHeight

    // Box along X axis, then rotate around Y to align with segment on XZ plane
    const geom = new THREE.BoxGeometry(length, heightPx, thicknessPx)
    const mat = new THREE.MeshPhongMaterial({ color: 0x8a8a8a })
    const mesh = new THREE.Mesh(geom, mat)

    // Midpoint; map image y (downwards) to 3D z (upwards negative)
    const mx = (x1 + x2) / 2 - cx
    const my = (y1 + y2) / 2 - cy
    mesh.position.set(mx, heightPx / 2, -my)

    const angle = Math.atan2(dy, dx)
    mesh.rotation.y = -angle // because we mapped z = -y

    wallsGroup.add(mesh)
  }
}

function init() {
  const w = container.value.clientWidth || 800
  const h = container.value.clientHeight || 600

  renderer = new THREE.WebGLRenderer({ antialias: true })
  renderer.setSize(w, h)
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2))
  container.value.appendChild(renderer.domElement)

  scene = new THREE.Scene()
  scene.background = new THREE.Color(0x1a1a1a)

  camera = new THREE.PerspectiveCamera(50, w / h, 0.1, 10000)
  camera.position.set(0, 600, 600)

  controls = new OrbitControls(camera, renderer.domElement)
  controls.target.set(0, 0, 0)
  controls.enableDamping = true

  // Lights
  scene.add(new THREE.AmbientLight(0xffffff, 0.6))
  const dir = new THREE.DirectionalLight(0xffffff, 0.6)
  dir.position.set(300, 500, 300)
  scene.add(dir)

  // Helpers
  const grid = new THREE.GridHelper(2000, 40, 0x444444, 0x222222)
  scene.add(grid)
  const axes = new THREE.AxesHelper(200)
  scene.add(axes)

  buildWalls()

  const onResize = () => {
    const W = container.value.clientWidth || 800
    const H = container.value.clientHeight || 600
    renderer.setSize(W, H)
    camera.aspect = W / H
    camera.updateProjectionMatrix()
  }
  window.addEventListener('resize', onResize)
  // store to remove later
  init._onResize = onResize

  const tick = () => {
    controls.update()
    renderer.render(scene, camera)
    animationId = requestAnimationFrame(tick)
  }
  tick()
}

onMounted(init)

onUnmounted(() => {
  cancelAnimationFrame(animationId)
  window.removeEventListener('resize', init._onResize)
  clearScene()
  controls?.dispose?.()
  renderer?.dispose?.()
})

watch(() => props.walls, () => {
  if (!scene) return
  buildWalls()
}, { deep: true })
</script>

<template>
  <div ref="container" style="width: 100%; height: 520px; border: 1px solid #333; border-radius: 6px; overflow: hidden;"></div>
</template>

<style scoped>
</style>

