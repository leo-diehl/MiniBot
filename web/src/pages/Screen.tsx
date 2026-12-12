import { type KeyboardEvent, useRef, useState } from "react"
import { ArrowLeft, X } from "lucide-react"
import { cn } from "cn"
import { Button } from "@/components/ui/button"
import { useMedia } from "@/lib/useMedia"
import {
  type Area,
  type AreaInfo,
  USUAL_SIZE,
  areasOf,
  look,
  missingRoles,
  shownIn,
  usedBy,
} from "@/model/screen"
import { plural } from "@/model/words"
import { AreaPanel, ContainerPanel, CutOut } from "@/screen/Panels"
import { Picture } from "@/screen/Picture"
import { Scene } from "@/screen/Scene"
import { useStore } from "@/state/store"

export function ScreenPage() {
  const s = useStore()
  const { areas, size, setup, sub, open, setArea, session } = s
  const narrow = useMedia("(max-width: 759px)")
  const wide = useMedia("(min-width: 1200px)")
  const [drawing, setDrawing] = useState(false)
  const past = useRef<[string, Area | null][]>([])

  const infos = areasOf(setup)
  const uses = { flow: s.draft, spells: s.spells, setup, on: s.on }
  const seenIn = (a: AreaInfo) =>
    look(
      a,
      areas[a.id],
      size,
      shownIn(a.id, session, setup.foods),
      s.missingDigits
    )
  const needed = (a: AreaInfo) => usedBy(a, uses).length > 0
  const toDo = infos.filter(
    (a) => needed(a) && (!seenIn(a).ok || areas[a.id]?.guess)
  )
  const chosen = infos.find((a) => a.id === sub)
  const containers = sub === "containers"
  const next = toDo.find((a) => a.id !== chosen?.id)
  const newSize = size.w !== USUAL_SIZE.w

  const choose = (id: string | null) => {
    setDrawing(false)
    open("screen", id)
  }
  const change = (area: Area | null) => {
    if (!chosen) return
    past.current.push([chosen.id, areas[chosen.id] ?? null])
    setArea(chosen.id, area)
  }
  const goNext = () => {
    if (!next) return
    choose(next.id)
    setDrawing(!areas[next.id])
  }
  const confirm = () => {
    if (!chosen || !areas[chosen.id]) return
    change({ ...areas[chosen.id]!, guess: false })
    if (next) goNext()
  }
  const keys = (e: KeyboardEvent) => {
    if ((e.target as HTMLElement).matches("input, textarea, [role=combobox]"))
      return
    const area = chosen && areas[chosen.id]
    if (e.key === "Escape") {
      e.preventDefault()
      return drawing ? setDrawing(false) : choose(null)
    }
    if (e.metaKey && e.key.toLowerCase() === "z") {
      e.preventDefault()
      const last = past.current.pop()
      if (last) setArea(...last)
      return
    }
    if (!area || e.metaKey) return
    if (
      e.key === "Enter" &&
      area.guess &&
      !(e.target as HTMLElement).matches("button")
    )
      return confirm()
    const by = e.shiftKey && !e.altKey ? 10 : 1
    const step = {
      ArrowLeft: [-by, 0],
      ArrowRight: [by, 0],
      ArrowUp: [0, -by],
      ArrowDown: [0, by],
    }[e.key]
    if (!step) return
    e.preventDefault()
    const [dx, dy] = step
    if (!e.altKey)
      return change({ ...area, x: area.x + dx, y: area.y + dy, guess: false })
    const size = e.shiftKey
      ? { x: area.x + dx, y: area.y + dy, w: area.w - dx, h: area.h - dy }
      : { ...area, w: area.w + dx, h: area.h + dy }
    if (size.w >= 4 && size.h >= 4) change({ ...size, guess: false })
  }

  const scene = (
    <Scene
      size={size}
      setup={setup}
      mana={Math.floor(session.mana)}
      soul={Math.floor(session.soul)}
      capacity={session.capacity}
    />
  )
  const groups: [string, AreaInfo[]][] = [
    ["Numbers", infos.filter((a) => a.kind === "number")],
    ["Pictures", infos.filter((a) => a.kind === "picture")],
    ["Places", infos.filter((a) => a.kind === "point")],
  ]
  const row = (
    id: string,
    label: string,
    text: string,
    bad: boolean,
    thumb?: React.ReactNode
  ) => (
    <li key={id}>
      <button
        type="button"
        aria-current={sub === id || undefined}
        onClick={() => choose(id)}
        className={cn(
          "flex min-h-12 w-full items-center gap-3 rounded-sm px-2 py-1 text-left hover:bg-card",
          sub === id && "bg-muted hover:bg-muted"
        )}
      >
        <span className="flex h-7 w-14 shrink-0 items-center justify-center overflow-hidden bg-field">
          {thumb}
        </span>
        <span className="min-w-0">
          <span className="block font-medium">{label}</span>
          <span
            className={cn(
              "block truncate text-xs",
              bad ? "text-needs" : "text-muted-foreground"
            )}
          >
            {text}
          </span>
        </span>
      </button>
    </li>
  )
  const missing = missingRoles(s.bags)
  const list = (
    <div className="space-y-4 p-4 max-[760px]:p-3">
      <p className="px-2 text-xs text-muted-foreground">
        Window {size.w} × {size.h}, Retina
        {newSize && ", new"} ·{" "}
        {infos.filter((a) => areas[a.id] && !areas[a.id]!.guess).length} of{" "}
        {infos.length} areas set
      </p>
      {toDo.length > 0 && (
        <div className="border-l-3 border-needs py-0.5 pl-3">
          <p>
            {newSize ? "New window size. " : ""}
            {plural(toDo.length, "area")} to {newSize ? "check" : "fix"} for
            what you have turned on.
          </p>
          <Button
            size="sm"
            variant="outline"
            className="mt-2"
            onClick={() => {
              choose(toDo[0].id)
              setDrawing(!areas[toDo[0].id])
            }}
          >
            Do them one by one
          </Button>
        </div>
      )}
      {groups.map(([name, list]) => (
        <section key={name} aria-label={name}>
          <h2 className="mb-1 px-2 text-xs text-muted-foreground">{name}</h2>
          <ul>
            {list.map((a) => {
              const seen = seenIn(a)
              const area = areas[a.id]
              return row(
                a.id,
                a.label,
                area?.guess
                  ? "Is this right?"
                  : !needed(a) && !area
                    ? "Not needed"
                    : seen.text,
                needed(a) && (!seen.ok || !!area?.guess),
                area && (
                  <CutOut rect={area} className="h-7 w-14">
                    {scene}
                  </CutOut>
                )
              )
            })}
          </ul>
        </section>
      ))}
      <section aria-label="Containers">
        <h2 className="mb-1 px-2 text-xs text-muted-foreground">Bags</h2>
        <ul>
          {row(
            "containers",
            "Containers",
            missing.length
              ? `Still needed: ${missing.join(" and ")}`
              : "Work bag, deposit, supply",
            s.on.restock && missing.length > 0
          )}
        </ul>
      </section>
    </div>
  )
  const picture = (
    <Picture
      size={size}
      infos={infos}
      areas={areas}
      chosen={chosen}
      drawing={drawing}
      onChoose={choose}
      onChange={change}
      onDrawn={(area) => {
        change(area)
        setDrawing(false)
      }}
    >
      {scene}
    </Picture>
  )
  const panel = containers ? (
    <ContainerPanel />
  ) : chosen ? (
    <AreaPanel
      key={chosen.id}
      info={chosen}
      area={areas[chosen.id] ?? null}
      seen={seenIn(chosen)}
      users={usedBy(chosen, uses)}
      drawing={drawing}
      scene={scene}
      next={next}
      onDraw={setDrawing}
      onChange={change}
      onConfirm={confirm}
      onNext={goNext}
    />
  ) : null

  if (narrow)
    return panel ? (
      <div onKeyDown={keys}>
        <div className="p-3 pb-2">
          <Button
            size="sm"
            variant="ghost"
            className="-ml-2"
            onClick={() => choose(null)}
          >
            <ArrowLeft /> Screen
          </Button>
        </div>
        {chosen && <div className="h-64">{picture}</div>}
        <div className="p-3">{panel}</div>
      </div>
    ) : (
      list
    )
  return (
    <div className="flex h-full" onKeyDown={keys}>
      <div className="w-[300px] shrink-0 overflow-auto border-r border-border">
        {list}
      </div>
      <div
        className="relative min-w-0 flex-1 outline-offset-[-2px]!"
        tabIndex={0}
        role="application"
        aria-label="Game picture. Arrow keys move the chosen frame."
      >
        {picture}
        {!panel && (
          <p className="pointer-events-none absolute top-3 left-3 rounded-sm bg-background/85 px-2 py-1">
            Choose an area on the left, or click one in the picture.
          </p>
        )}
      </div>
      {panel && (
        <aside
          className={cn(
            "overflow-auto border-l border-border bg-card p-4",
            wide
              ? "w-[380px] shrink-0"
              : "absolute top-[59px] right-0 bottom-0 z-20 w-[340px]"
          )}
        >
          <div className="relative">
            <Button
              size="icon-sm"
              variant="ghost"
              aria-label="Close"
              className="absolute -top-1 -right-1"
              onClick={() => choose(null)}
            >
              <X />
            </Button>
            {panel}
          </div>
        </aside>
      )}
    </div>
  )
}
