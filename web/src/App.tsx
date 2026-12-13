import { useEffect } from "react"
import { Activity, Clock3, Crosshair, History, Workflow } from "lucide-react"
import { cn } from "cn"
import { Toaster } from "@/components/ui/sonner"
import { TooltipProvider } from "@/components/ui/tooltip"
import { phaseOf } from "@/model/flow"
import { clock } from "@/model/words"
import { LIVE } from "@/state/isLive"
import { stateOf } from "@/model/session"
import { PAGES, Search } from "@/parts/Search"
import { Prototype } from "@/parts/Prototype"
import { SessionBar } from "@/parts/SessionBar"
import { FlowPage } from "@/pages/Flow"
import { ActivitiesPage } from "@/pages/Activities"
import { HistoryPage } from "@/pages/History"
import { ScreenPage } from "@/pages/Screen"
import { Now } from "@/pages/Now"
import { incidentsOf, pastOf } from "@/model/history"
import { type Page, blockers, useProblems, useStore } from "@/state/store"
import { useActivities } from "@/state/useActivities"

const ICONS = {
  now: Clock3,
  flow: Workflow,
  activities: Activity,
  screen: Crosshair,
  history: History,
}

function Nav() {
  const store = useStore()
  const { page, go, seen, session } = store
  const needSetup = useActivities().filter((a) => a.role === "needs").length
  // A number on a page: there is something to do there.
  const counts: Partial<Record<Page, number>> = {
    flow: useProblems().length,
    activities: needSetup,
    screen: blockers(store).filter((b) => b.page === "screen").length,
    history: store.bot
      ? 0
      : session.track.length
        ? incidentsOf(pastOf(session, "current")).filter(
            (i) => !seen.includes(i.id)
          ).length
        : 0,
  }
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
            {counts[p.id] ? (
              <span
                className={cn(
                  "absolute top-1.5 right-3 min-w-4 rounded-sm bg-background px-1 text-[11px] leading-4 ring-1 max-[760px]:right-1/4",
                  p.id === "history"
                    ? "text-selection ring-selection"
                    : "text-needs ring-needs"
                )}
              >
                {counts[p.id]}
                <span className="sr-only">
                  {p.id === "history" ? " new incidents" : " to fix"}
                </span>
              </span>
            ) : null}
          </button>
        )
      })}
    </nav>
  )
}

/** Better no page than one that shows made-up data beside the real bot. */
function NotConnected({ page }: { page: Page }) {
  const label = PAGES.find((p) => p.id === page)!.label
  return (
    <div className="max-w-xl p-5">
      <h1 className="text-lg font-semibold">{label} isn't connected yet</h1>
      <p className="mt-2 text-muted-foreground">
        {page === "history"
          ? "Earlier sessions aren't shown here yet. What happened in this one is on Now."
          : "For now, set this up in the MiniBot window."}
      </p>
    </div>
  )
}

function Shell() {
  const { page, tick, speed, session, inUse, spells, bot } = useStore()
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
  const state = stateOf(session, inUse, spells)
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
  if (bot && !bot.known)
    return (
      <div className="flex h-dvh items-center justify-center" role="status">
        {bot.lostAt
          ? "MiniBot doesn't answer. Open it, and this page goes on by itself."
          : "Connecting to MiniBot…"}
      </div>
    )
  return (
    <div className="flex h-dvh flex-col">
      {bot?.lostAt && (
        <p
          role="alert"
          className="border-b border-needs px-5 py-2 text-needs max-[760px]:px-3"
        >
          MiniBot hasn't answered since {clock(bot.lostAt)}. What you see here
          may be out of date.
        </p>
      )}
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
          ) : bot ? (
            <NotConnected page={page} />
          ) : page === "activities" ? (
            <ActivitiesPage />
          ) : page === "screen" ? (
            <ScreenPage />
          ) : (
            <HistoryPage />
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
      {framed || LIVE ? (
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
