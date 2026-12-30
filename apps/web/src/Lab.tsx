import { useEffect, useRef, useState } from 'react'
import type { KeyboardEvent, PointerEvent } from 'react'
import { ArrowLeftRight, Focus, Minus, Plus, RotateCcw, Scan } from 'lucide-react'
import type { Inspection } from './types'
import './lab.css'

type Mode = 'Original' | 'Split' | 'Heatmap'
type Point = { x: number; y: number }
const origin = { x: 0, y: 0 }
const clamp = (n: number, min: number, max: number) => Math.max(min, Math.min(max, n))

/** Fit both images and their native-coordinate annotations to one shared rectangle. */
function LabFrame({ item }: { item: Inspection }) {
  const [mode, setMode] = useState<Mode>('Heatmap')
  const [opacity, setOpacity] = useState(90)
  const [split, setSplit] = useState(50)
  const [zoom, setZoom] = useState(1)
  const [pan, setPan] = useState(origin)
  const [pointer, setPointer] = useState<Point>()
  const [region, setRegion] = useState(true)
  const [sourceReady, setSourceReady] = useState(false)
  const [overlayReady, setOverlayReady] = useState(false)
  const [error, setError] = useState(false)
  const [size, setSize] = useState({ w: 0, h: 0 })
  const view = useRef<HTMLDivElement>(null)
  const drag = useRef<{ id: number; delta: Point } | null>(null)

  useEffect(() => {
    const el = view.current!
    const observer = new ResizeObserver(([entry]) => {
      setSize({ w: entry.contentRect.width, h: entry.contentRect.height })
    })
    observer.observe(el)
    return () => observer.disconnect()
  }, [])

  const fit = Math.min(size.w / item.width, size.h / item.height)
  const width = fit * item.width * zoom
  const height = fit * item.height * zoom
  function constrain(point: Point, factor = 1): Point {
    const dx = Math.max(0, (width * factor - size.w) / 2)
    const dy = Math.max(0, (height * factor - size.h) / 2)
    return { x: clamp(point.x, -dx, dx), y: clamp(point.y, -dy, dy) }
  }
  const offset = constrain(pan)
  const left = (size.w - width) / 2 + offset.x
  const top = (size.h - height) / 2 + offset.y
  const frame = { width, height, left, top }
  const overlay = mode !== 'Original'
  const ready = sourceReady && overlayReady

  function changeZoom(value: number) {
    const next = clamp(value, 1, 5)
    const ratio = next / zoom
    setPan(constrain({ x: offset.x * ratio, y: offset.y * ratio }, ratio))
    setZoom(next)
    setPointer(undefined)
  }

  function begin(e: PointerEvent<HTMLDivElement>) {
    if (zoom === 1 || !e.isPrimary || e.button !== 0) return
    e.currentTarget.setPointerCapture(e.pointerId)
    drag.current = { id: e.pointerId, delta: { x: e.clientX - offset.x, y: e.clientY - offset.y } }
  }

  function move(e: PointerEvent<HTMLDivElement>) {
    if (drag.current?.id === e.pointerId) {
      const { delta } = drag.current
      setPan(constrain({ x: e.clientX - delta.x, y: e.clientY - delta.y }))
      setPointer(undefined)
      return
    }
    const bounds = e.currentTarget.getBoundingClientRect()
    const x = Math.floor(((e.clientX - bounds.left - left) * item.width) / width)
    const y = Math.floor(((e.clientY - bounds.top - top) * item.height) / height)
    setPointer(x >= 0 && y >= 0 && x < item.width && y < item.height ? { x, y } : undefined)
  }

  function keyPan(e: KeyboardEvent<HTMLDivElement>) {
    if (e.target !== e.currentTarget) return
    const delta = 28
    const arrows: Record<string, Point> = {
      ArrowUp: { x: 0, y: delta },
      ArrowDown: { x: 0, y: -delta },
      ArrowLeft: { x: delta, y: 0 },
      ArrowRight: { x: -delta, y: 0 },
    }
    if (arrows[e.key] && zoom > 1) {
      e.preventDefault()
      setPan(constrain({ x: offset.x + arrows[e.key].x, y: offset.y + arrows[e.key].y }))
    } else if (e.key === '+' || e.key === '=') changeZoom(zoom + 0.5)
    else if (e.key === '-') changeZoom(zoom - 0.5)
    else if (e.key === '0') changeZoom(1)
  }

  function slide(e: PointerEvent<HTMLDivElement>) {
    if (!e.currentTarget.hasPointerCapture(e.pointerId) || !view.current) return
    const box = view.current.getBoundingClientRect()
    setSplit(clamp(Math.round(((e.clientX - box.left) / box.width) * 100), 0, 100))
  }

  function keySlide(e: KeyboardEvent<HTMLDivElement>) {
    const keys: Record<string, number> = {
      ArrowLeft: split - 1,
      ArrowRight: split + 1,
      ArrowUp: split + 1,
      ArrowDown: split - 1,
      Home: 0,
      End: 100,
      PageUp: split + 10,
      PageDown: split - 10,
    }
    if (Object.hasOwn(keys, e.key)) {
      e.preventDefault()
      setSplit(clamp(keys[e.key], 0, 100))
    }
  }

  return (
    <>
      <div className="lab-toolbar">
        <div className="lab-modes" role="group" aria-label="Inspection view">
          {(['Original', 'Split', 'Heatmap'] as Mode[]).map((name) => (
            <button key={name} aria-pressed={mode === name} onClick={() => setMode(name)}>
              {name}
            </button>
          ))}
        </div>
        <div className="lab-tools" role="group" aria-label="Image controls">
          <button
            disabled={zoom === 1}
            aria-label="Zoom out"
            title="Zoom out"
            onClick={() => changeZoom(zoom - 0.5)}
          >
            <Minus size={16} />
          </button>
          <code>{zoom.toFixed(1)}×</code>
          <button
            disabled={zoom >= 5}
            aria-label="Zoom in"
            title="Zoom in"
            onClick={() => changeZoom(zoom + 0.5)}
          >
            <Plus size={16} />
          </button>
          <button
            disabled={zoom === 1}
            aria-label="Reset zoom and pan"
            title="Reset view"
            onClick={() => changeZoom(1)}
          >
            <RotateCcw size={15} />
          </button>
          <button
            className="lab-box-toggle"
            disabled={!item.regions.length || !overlay}
            aria-label="Show anomaly bounds"
            aria-pressed={region && overlay && !!item.regions.length}
            title={item.regions.length ? 'Toggle anomaly bounds' : 'No anomaly bounds'}
            onClick={() => setRegion(!region)}
          >
            <Scan size={17} />
          </button>
        </div>
      </div>
      <div className="lab-stage">
        <div
          ref={view}
          className={'lab-view' + (zoom > 1 ? ' lab-zoomed' : '')}
          tabIndex={0}
          role="group"
          aria-label="Inspection image. Use plus or minus to zoom, arrow keys to pan, and zero to reset."
          onKeyDown={keyPan}
          onPointerDown={begin}
          onPointerMove={move}
          onPointerLeave={() => setPointer(undefined)}
          onLostPointerCapture={() => {
            drag.current = null
          }}
        >
          <div className="lab-frame" style={frame}>
            <img
              src={item.image}
              alt={'Original inspection · ' + item.sample}
              draggable={false}
              onLoad={() => setSourceReady(true)}
              onError={() => setError(true)}
            />
          </div>
          <div
            className="lab-layer"
            aria-hidden={!overlay}
            style={{
              visibility: overlay && ready ? 'visible' : 'hidden',
              clipPath: mode === 'Split' ? 'inset(0 0 0 ' + split + '%)' : undefined,
            }}
          >
            <div className="lab-frame" style={frame}>
              <img
                src={item.heatmap}
                alt={'Anomaly map · ' + item.regions.length + ' bounded regions'}
                draggable={false}
                style={{ opacity: opacity / 100 }}
                onLoad={() => setOverlayReady(true)}
                onError={() => setError(true)}
              />
              {region &&
                item.regions.map(([x, y, r, b], i) => (
                  <span
                    key={i}
                    className="lab-bounds"
                    style={{
                      left: (x / item.width) * 100 + '%',
                      top: (y / item.height) * 100 + '%',
                      width: ((r - x) / item.width) * 100 + '%',
                      height: ((b - y) / item.height) * 100 + '%',
                    }}
                  />
                ))}
            </div>
          </div>
        </div>
        <div aria-hidden className="lab-reticle">
          <span />
          <span />
          <span />
          <span />
        </div>
        {ready && overlay && <div aria-hidden className="lab-sweep" />}
        {error && (
          <p className="lab-message" role="alert">
            Image unavailable. Refresh the workspace to renew access.
          </p>
        )}
        {!ready && !error && (
          <p className="lab-message" role="status">
            Loading inspection…
          </p>
        )}
        {ready && mode === 'Split' && (
          <>
            <span className="lab-split-label" aria-hidden>
              Original
            </span>
            <span className="lab-split-label lab-right" aria-hidden>
              Heatmap
            </span>
            <span className="lab-divider" style={{ left: split + '%' }} aria-hidden>
              <ArrowLeftRight size={16} />
            </span>
            <div
              className="lab-handle"
              style={{ left: split + '%' }}
              role="slider"
              tabIndex={0}
              aria-label="Original and heatmap divider"
              aria-valuemin={0}
              aria-valuemax={100}
              aria-valuenow={split}
              aria-valuetext={split + '% original'}
              onPointerDown={(e) => {
                if (e.isPrimary) e.currentTarget.setPointerCapture(e.pointerId)
              }}
              onPointerMove={slide}
              onKeyDown={keySlide}
            />
          </>
        )}
        {pointer && (
          <code className="lab-pointer">
            x {pointer.x} · y {pointer.y}
          </code>
        )}
      </div>
      <div className="lab-toolbar lab-legend">
        <label>
          Opacity
          <input
            type="range"
            min="0"
            max="100"
            aria-label="Heatmap opacity"
            value={opacity}
            disabled={!overlay}
            onChange={(e) => setOpacity(e.target.valueAsNumber)}
          />
          <code>{opacity}%</code>
        </label>
        <span>
          Low <i /> High
        </span>
      </div>
      <div className="lab-source">
        <code>
          <Focus size={14} /> {item.width} × {item.height} px
        </code>
        <code>
          {item.regions.length
            ? item.regions
                .map(([x, y, r, b]) => 'Box (' + x + ', ' + y + ') – (' + r + ', ' + b + ')')
                .join(' · ')
            : 'No marked region'}
        </code>
      </div>
    </>
  )
}

export default function Lab({ item, compact = false }: { item: Inspection; compact?: boolean }) {
  return (
    <section className={'lab' + (compact ? ' lab-compact' : '')} aria-label="Inspection image lab">
      <LabFrame item={item} key={item.id} />
    </section>
  )
}
