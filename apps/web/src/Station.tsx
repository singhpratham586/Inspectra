import { useEffect, useRef, useState } from 'react'
import * as T from 'three'
import { RoomEnvironment } from 'three/examples/jsm/environments/RoomEnvironment.js'
import { Rotate3D } from 'lucide-react'

/** Geometry only. The inspection API never reads this canvas. */
export default function Station() {
  const ref = useRef<HTMLDivElement>(null)
  const [fallback, fail] = useState(false),
    [angle, change] = useState(0)
  useEffect(() => {
    const host = ref.current!
    let renderer: T.WebGLRenderer
    try {
      renderer = new T.WebGLRenderer({ antialias: true, alpha: true })
    } catch {
      fail(true)
      return
    }
    const scene = new T.Scene(),
      camera = new T.PerspectiveCamera(38, 1, 0.1, 50),
      canvas = renderer.domElement
    host.appendChild(canvas)
    const pmrem = new T.PMREMGenerator(renderer),
      room = new RoomEnvironment(),
      env = pmrem.fromScene(room)
    scene.environment = env.texture
    renderer.toneMapping = T.ACESFilmicToneMapping
    renderer.toneMappingExposure = 1.32
    renderer.setPixelRatio(Math.min(devicePixelRatio, 1.75))
    const steel = new T.MeshStandardMaterial({ color: 0xcbd0d4, roughness: 0.26, metalness: 0.93 })
    const black = new T.MeshStandardMaterial({ color: 0x161b21, roughness: 0.32, metalness: 0.68 })
    const light = new T.MeshBasicMaterial({ color: 0x5be8cf })
    function mesh(g: T.BufferGeometry, m: T.Material, y: number) {
      const obj = new T.Mesh(g, m)
      obj.position.y = y
      scene.add(obj)
      return obj
    }
    function ring(r: number, bore: number, y: number, h: number, holes = false) {
      const shape = new T.Shape()
      shape.absarc(0, 0, r, 0, Math.PI * 2, false)
      function hole(x: number, z: number, rad: number) {
        const path = new T.Path()
        path.absarc(x, z, rad, 0, Math.PI * 2, true)
        shape.holes.push(path)
      }
      hole(0, 0, bore)
      if (holes)
        for (let i = 0; i < 8; i++)
          hole(1.56 * Math.cos((i * Math.PI) / 4), 1.56 * Math.sin((i * Math.PI) / 4), 0.17)
      const g = new T.ExtrudeGeometry(shape, {
        depth: h,
        bevelThickness: 0.023,
        bevelSize: 0.024,
        bevelSegments: 3,
        curveSegments: 60,
      })
      mesh(g, steel, y).rotation.x = -Math.PI / 2
    }
    ring(2, 0.7, -0.53, 0.43, true)
    ring(1, 0.7, -0.09, 0.14)
    for (let i = -4; i <= 4; i++) mesh(new T.BoxGeometry(8, 0.26, 0.67), black, -0.7).position.z = i * 0.72
    for (const [radius, y, h] of [
      [0.67, 2.68, 0.97],
      [0.75, 2.28, 0.22],
      [0.6, 2.03, 0.28],
      [0.56, 1.84, 0.08],
    ])
      mesh(new T.CylinderGeometry(radius, radius, h, 80), black, y)
    for (let i = 0; i < 16; i++) mesh(new T.CylinderGeometry(0.69, 0.69, 0.024, 84), black, 2.43 + i * 0.042)
    mesh(new T.CylinderGeometry(0.5, 0.5, 0.021, 80), light, 1.79)
    mesh(
      new T.CylinderGeometry(0.46, 1.7, 1.83, 80, 1, true),
      new T.MeshBasicMaterial({
        color: 0x52ffdf,
        transparent: true,
        opacity: 0.065,
        depthWrite: false,
        side: T.DoubleSide,
      }),
      0.879,
    )
    mesh(new T.BoxGeometry(3.98, 0.018, 0.018), light, 0.1)
    const rim = new T.DirectionalLight(0xd3f7ff, 3.5)
    rim.position.set(2, 4, 2)
    scene.add(rim)
    let yaw = [0.68, 1.8, 3.8][angle],
      pitch = [0.41, 0.24, 0.7][angle],
      visible = true,
      grab: number | undefined
    function draw() {
      if (!visible) return
      camera.position.set(
        8 * Math.cos(pitch) * Math.sin(yaw),
        0.6 + 8 * Math.sin(pitch),
        8 * Math.cos(pitch) * Math.cos(yaw),
      )
      camera.lookAt(0, 0.6, 0)
      renderer.render(scene, camera)
    }
    const obs = new IntersectionObserver(([e]) => {
      visible = e.isIntersecting
      draw()
    })
    obs.observe(host)
    const resize = new ResizeObserver(() => {
      const { clientWidth: w, clientHeight: h } = host
      renderer.setSize(w, h)
      camera.aspect = w / h
      camera.updateProjectionMatrix()
      draw()
    })
    resize.observe(host)
    canvas.onpointerdown = (e) => {
      grab = e.clientX
      canvas.setPointerCapture(e.pointerId)
    }
    canvas.onpointermove = (e) => {
      if (grab !== undefined) {
        yaw += (grab - e.clientX) * 0.009
        grab = e.clientX
        draw()
      }
    }
    canvas.onlostpointercapture = () => {
      grab = undefined
    }
    canvas.tabIndex = 0
    canvas.setAttribute('aria-label', 'Illustrative camera. Drag horizontally or use arrow keys to rotate.')
    canvas.onkeydown = (e) => {
      if (['ArrowLeft', 'ArrowRight', 'ArrowUp', 'ArrowDown'].includes(e.key)) {
        e.preventDefault()
        yaw += e.key === 'ArrowLeft' ? -0.17 : e.key === 'ArrowRight' ? 0.17 : 0
        pitch = T.MathUtils.clamp(
          pitch + (e.key === 'ArrowUp' ? 0.08 : e.key === 'ArrowDown' ? -0.08 : 0),
          0.08,
          1.1,
        )
        draw()
      }
    }
    return () => {
      obs.disconnect()
      resize.disconnect()
      scene.traverse((o) => {
        if (o instanceof T.Mesh) {
          o.geometry.dispose()
          o.material.dispose()
        }
      })
      env.dispose()
      room.dispose()
      pmrem.dispose()
      renderer.dispose()
      canvas.remove()
    }
  }, [angle])
  return fallback ? (
    <>
      <div className="photo" />
      <p className="station-load">WebGL unavailable · 2D view</p>
    </>
  ) : (
    <div className="station-wrap" ref={ref}>
      <button className="btn ghost small station-control" onClick={() => change((angle + 1) % 3)}>
        <Rotate3D size={16} /> Change view · {angle + 1}/3
      </button>
    </div>
  )
}
