import {
  createContext,
  useContext,
  useEffect,
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
} from "react"
import {
  type Edge,
  type EdgeProps,
  type Node,
  type NodeProps,
  Handle,
  MarkerType,
  Position,
  ReactFlow,
  ReactFlowProvider,
  BaseEdge,
  useConnection,
  useReactFlow,
  useViewportStore as useView,
} from "@xyflow/react"
import { Maximize, Minus, Plus } from "lucide-react"
import { cn } from "cn"
import { Button } from "@/components/ui/button"
import { isEnd, phaseOf } from "@/model/flow"
import { stateOf } from "@/model/session"
import { Tip } from "@/parts/basics"
import { useStore } from "@/state/store"
import { actions } from "./actions"
import { CARD, type Size, layoutOf } from "./layout"
import { PhaseBody } from "./PhaseCard"
import { lit, useHover, useShown } from "./useShown"

const Report = createContext<(id: string, size: Size) => void>(() => {})
const levelAt = (zoom: number) =>
  (zoom >= 0.8 ? 3 : zoom >= 0.5 ? 2 : 1) as 1 | 2 | 3

function useLit() {
  const { flow } = useShown()
  const selection = useStore((s) => s.selection)
  const hover = useHover()
  return {
    chosen: useMemo(() => lit(flow, selection), [flow, selection]),
    pointed: useMemo(
      () =>
        lit(
          flow,
          hover.rule
            ? { rule: hover.rule }
            : hover.phase
              ? { phase: hover.phase }
              : null
        ),
      [flow, hover.rule, hover.phase]
    ),
  }
}

function PhaseNode({ id }: NodeProps) {
  const { flow, live, spells } = useShown()
  const report = useContext(Report)
  const level = useView((s) => levelAt(s.transform[2]))
  const connecting = useConnection((c) => c.inProgress)
  const selection = useStore((s) => s.selection)
  const select = useStore((s) => s.select)
  const { chosen, pointed } = useLit()
  const card = useRef<HTMLDivElement>(null)
  const phase = phaseOf(flow, id)

  // Lines start at the rows, so the layout needs each row's place.
  useLayoutEffect(() => {
    const el = card.current
    if (!el) return
    const measure = () => {
      const rows: Record<string, number> = {}
      el.querySelectorAll<HTMLElement>("[data-rule]").forEach((row) => {
        let y = row.offsetHeight / 2
        for (
          let at: HTMLElement | null = row;
          at && at !== el;
          at = at.offsetParent as HTMLElement | null
        )
          y += at.offsetTop
        rows[row.dataset.rule!] = Math.round(y)
      })
      report(id, { height: el.offsetHeight, rows })
    }
    measure()
    const observer = new ResizeObserver(measure)
    observer.observe(el)
    return () => observer.disconnect()
  }, [id, report, flow])

  if (!phase) return null
  const now = live?.phase === id
  const waiting = now && stateOf(live, flow, spells).role !== "working"
  const selected = !!selection && "phase" in selection && selection.phase === id
  return (
    <div
      ref={card}
      role="group"
      tabIndex={0}
      data-item={id}
      aria-label={`${phase.label}${now ? ", current phase" : ""}`}
      key={now ? "now" : "not"}
      onClick={() => select({ phase: id })}
      onPointerEnter={() => useHover.setState({ phase: id })}
      onPointerLeave={() => useHover.setState({ phase: null })}
      className={cn(
        "relative overflow-hidden rounded-sm border bg-card text-sm transition-opacity",
        isEnd(phase) && "outline outline-offset-2 outline-border",
        now && (waiting ? "border-waiting" : "arrived border-working"),
        !now && pointed?.phases.has(id) && "border-control",
        selected && "outline-2 outline-offset-2 outline-selection",
        chosen &&
          !chosen.phases.has(id) &&
          !pointed?.phases.has(id) &&
          "opacity-45"
      )}
      style={{ width: CARD }}
    >
      <PhaseBody phase={phase} level={level} />
      <Handle
        type="target"
        position={Position.Left}
        className={cn(
          "inset-0! h-full! w-full! transform-none! rounded-none! border-0! bg-transparent!",
          !connecting && "pointer-events-none!"
        )}
      />
      {!isEnd(phase) && (
        <Handle
          type="source"
          position={Position.Right}
          title="Pull a line to another phase"
          className="top-auto! right-3! bottom-[10px]! translate-y-0!"
        />
      )}
    </div>
  )
}

function RuleEdge({ id, data, markerEnd }: EdgeProps) {
  const { flow, live, skipped } = useShown()
  const { chosen, pointed } = useLit()
  const rule = flow.rules.find((r) => r.id === id)
  if (!rule || !data?.path) return null
  const strong = chosen?.rules.has(id) || pointed?.rules.has(id)
  const ways = !chosen && live?.phase === rule.from
  const off = skipped(id)
  return (
    <BaseEdge
      path={data.path as string}
      markerEnd={markerEnd}
      interactionWidth={14}
      style={{
        stroke: strong ? "var(--selection)" : ways ? "var(--off)" : "#566364",
        strokeWidth: strong ? 2 : 1.5,
        strokeDasharray: off ? "3 4" : undefined,
        opacity: chosen && !strong ? 0.3 : 1,
      }}
    />
  )
}
const nodeTypes = { phase: PhaseNode }
const edgeTypes = { rule: RuleEdge }

function Canvas() {
  const { flow, live, readOnly } = useShown()
  const select = useStore((s) => s.select)
  const scenario = useStore((s) => s.scenario)
  const [sizes, setSizes] = useState<Record<string, Size>>({})
  const view = useReactFlow()
  const zoom = useView((s) => s.transform[2])
  const box = useRef<HTMLDivElement>(null)
  const [report] = useState(
    () => (id: string, size: Size) =>
      setSizes((all) =>
        JSON.stringify(all[id]) === JSON.stringify(size)
          ? all
          : { ...all, [id]: size }
      )
  )
  const layout = useMemo(() => layoutOf(flow, sizes), [flow, sizes])
  const nodes = useMemo<Node[]>(
    () =>
      layout.cards.map((c) => ({
        id: c.id,
        type: "phase",
        className: "gliding",
        position: { x: c.x, y: c.y },
        width: CARD,
        height: c.height,
        data: {},
      })),
    [layout]
  )
  const edges = useMemo<Edge[]>(
    () =>
      flow.rules
        .filter((r) => layout.lines[r.id])
        .map((r) => ({
          id: r.id,
          source: r.from,
          target: r.to!,
          type: "rule",
          data: { path: layout.lines[r.id] },
          markerEnd: {
            type: MarkerType.ArrowClosed,
            width: 14,
            height: 14,
            color: "#8b9896",
          },
        })),
    [flow, layout]
  )

  const show = (id: string) => {
    const c = layout.cards.find((x) => x.id === id)
    if (c)
      view.setCenter(c.x + CARD / 2, c.y + c.height / 2, {
        zoom: Math.max(0.8, view.getZoom()),
        duration: 200,
      })
  }
  /** Everything in view, unless that makes it too small to read: then the current phase at the top left. */
  const fit = (all = false) => {
    const el = box.current
    if (!el || !layout.cards.length) return
    const width = Math.max(...layout.cards.map((c) => c.x)) + CARD
    const height = Math.max(...layout.cards.map((c) => c.y + c.height))
    const whole = Math.min(
      (el.clientWidth - 48) / width,
      (el.clientHeight - 64) / (height + 24),
      1
    )
    const z = all ? Math.max(0.3, whole) : Math.max(0.6, whole)
    const at =
      whole >= z
        ? null
        : layout.cards.find((c) => c.id === (live?.phase ?? flow.initial))
    view.setViewport(
      {
        zoom: z,
        x: at
          ? Math.min(24, el.clientWidth / 2 - (at.x + CARD / 2) * z)
          : Math.max(24, (el.clientWidth - width * z) / 2),
        y: at
          ? Math.min(32, el.clientHeight / 2 - (at.y + at.height / 2) * z)
          : 32,
      },
      { duration: 0 }
    )
  }
  const measured = flow.phases.every((p) => sizes[p.id])
  const fitted = useRef("")
  useEffect(() => {
    if (!measured || fitted.current === scenario) return
    fitted.current = scenario
    fit()
  })
  useEffect(() => {
    const go = (e: Event) => {
      const id = (e as CustomEvent<string>).detail
      if (id === "fit") fit(true)
      else if (id === "in") view.zoomIn()
      else if (id === "out") view.zoomOut()
      else show(id)
    }
    window.addEventListener("flow:show", go)
    return () => window.removeEventListener("flow:show", go)
  })
  return (
    <Report.Provider value={report}>
      <div ref={box} className="relative min-h-0 flex-1">
        <ReactFlow
          nodes={nodes}
          edges={edges}
          nodeTypes={nodeTypes}
          edgeTypes={edgeTypes}
          minZoom={0.3}
          maxZoom={1.25}
          nodesDraggable={false}
          nodesFocusable={false}
          edgesFocusable={false}
          nodesConnectable={!readOnly}
          elementsSelectable
          panOnScroll
          zoomOnDoubleClick={false}
          deleteKeyCode={null}
          disableKeyboardA11y
          onPaneClick={() => select(null)}
          onEdgeClick={(_, e) => select({ rule: e.id })}
          onEdgeMouseEnter={(_, e) => useHover.setState({ rule: e.id })}
          onEdgeMouseLeave={() => useHover.setState({ rule: null })}
          onConnect={(c) =>
            c.source !== c.target && actions.addRule(c.source, c.target)
          }
          connectionLineStyle={{ stroke: "var(--selection)", strokeWidth: 2 }}
        />
        <div className="absolute bottom-3 left-3 flex items-center rounded-sm border border-border bg-card">
          <Tip text="Zoom out">
            <Button
              size="icon-sm"
              variant="ghost"
              aria-label="Zoom out"
              onClick={() => view.zoomOut()}
            >
              <Minus />
            </Button>
          </Tip>
          <span className="w-11 text-center text-xs">
            {Math.round(zoom * 100)}%
          </span>
          <Tip text="Zoom in">
            <Button
              size="icon-sm"
              variant="ghost"
              aria-label="Zoom in"
              onClick={() => view.zoomIn()}
            >
              <Plus />
            </Button>
          </Tip>
          <Tip text="Show the whole flow">
            <Button size="sm" variant="ghost" onClick={() => fit(true)}>
              <Maximize /> Fit
            </Button>
          </Tip>
        </div>
      </div>
    </Report.Provider>
  )
}
export const Diagram = () => (
  <ReactFlowProvider>
    <Canvas />
  </ReactFlowProvider>
)
export const showInDiagram = (what: string) =>
  window.dispatchEvent(new CustomEvent("flow:show", { detail: what }))
