import { useEffect } from "react"
import { Activity, Clock3, Crosshair, History, Workflow } from "lucide-react"
import { cn } from "cn"
import { Toaster } from "@/components/ui/sonner"
import { TooltipProvider } from "@/components/ui/tooltip"
import { phaseOf } from "@/model/flow"
import { stateOf } from "@/model/session"
import { PAGES, Search } from "@/parts/Search"
import { Prototype } from "@/parts/Prototype"
import { SessionBar } from "@/parts/SessionBar"
import { FlowPage } from "@/pages/Flow"
import { Later } from "@/pages/Later"
import { Now } from "@/pages/Now"
import { useProblems, useStore } from "@/state/store"

const ICONS = {
  now: Clock3,
  flow: Workflow,
  activities: Activity,
  screen: Crosshair,
  history: History,
}

function Nav() {
  const { page, go } = useStore()
  const problems = useProblems().length
  return (
    <nav
      aria-label="Pages"
      className="flex shrink-0 max-[760px]:order-last max-[760px]:h-14 max-[760px]:border-t max-[760px]:border-border min-[761px]:w-[72px] min-[761px]:flex-col min-[761px]:border-r min-[761px]:border-border min-[761px]:pt-2"
    >
      {PAGES.map((p) => {
        const Icon = ICONS[p.id]
        return (
          <button
            key={p.id}
            type="button"
            aria-current={page === p.id ? "page" : undefined}
            onClick={() => go(p.id)}
            className={cn(
              "relative flex flex-col items-center justify-center gap-1 text-xs outline-offset-[-3px]! max-[760px]:flex-1 min-[761px]:h-14",
              page === p.id
                ? "text-foreground"
                : "text-muted-foreground hover:text-foreground"
            )}
          >
            {page === p.id && (
              <span
                aria-hidden
                className="absolute bg-foreground max-[760px]:inset-x-4 max-[760px]:top-0 max-[760px]:h-0.5 min-[761px]:inset-y-3 min-[761px]:left-0 min-[761px]:w-0.5"
              />
            )}
            <Icon className="size-5" strokeWidth={1.5} aria-hidden />
            {p.label}
            {p.id === "flow" && problems > 0 && (
              <span className="absolute top-1.5 right-4 min-w-4 rounded-sm bg-background px-1 text-[11px] leading-4 text-needs ring-1 ring-needs max-[760px]:right-1/4">
                {problems}
                <span className="sr-only"> problems</span>
              </span>
            )}
          </button>
        )
      })}
    </nav>
  )
}

function Shell() {
  const { page, tick, speed, session, inUse } = useStore()
  useEffect(() => {
    if (!speed) return
    // Fast time still moves in whole seconds, several per step.
    const each = speed > 10 ? speed / 10 : 1
    const timer = setInterval(
      () => {
        for (let i = 0; i < each; i++) tick()
      },
      speed > 10 ? 100 : 1000 / speed
    )
    return () => clearInterval(timer)
  }, [speed, tick])
  const state = stateOf(session, inUse)
  const title = [
    state.word,
    state.look === "working"
      ? phaseOf(inUse, session.phase)?.label
      : state.detail,
    "MiniBot",
  ]
    .filter(Boolean)
    .join(" · ")
  useEffect(() => {
    document.title = title
  }, [title])
  return (
    <div className="flex h-dvh flex-col">
      <SessionBar />
      <div className="flex min-h-0 flex-1 max-[760px]:flex-col">
        <Nav />
        <main
          className={cn(
            "min-h-0 min-w-0 flex-1",
            page !== "flow" && "overflow-auto"
          )}
        >
          {page === "now" ? (
            <Now />
          ) : page === "flow" ? (
            <FlowPage />
          ) : (
            <Later page={page} />
          )}
        </main>
      </div>
      <Search />
    </div>
  )
}

export default function App() {
  const framed = new URLSearchParams(location.search).has("framed")
  return (
    <TooltipProvider>
      {framed ? (
        <Shell />
      ) : (
        <Prototype>
          <Shell />
        </Prototype>
      )}
      <Toaster position="bottom-center" />
    </TooltipProvider>
  )
}
