import { cn } from "cn"
import { ShieldCheck, ShieldOff, Square } from "lucide-react"
import { Button } from "@/components/ui/button"
import {
  Popover,
  PopoverContent,
  PopoverTrigger,
} from "@/components/ui/popover"
import { Switch } from "@/components/ui/switch"
import { blockers, useStore } from "@/state/store"
import { phaseOf } from "@/model/flow"
import { readQuick } from "@/model/quick"
import { stateOf } from "@/model/session"
import { countdown, plural, span } from "@/model/words"
import { useUnanswered, Waiting } from "./Conversation"
import { ROLE_TEXT, StateIcon, Tip } from "./basics"
import { Track } from "./Track"

export function useLimit() {
  const flow = useStore((s) => s.inUse)
  const end = readQuick(flow, "session_end")
  return end.state === "in_step" && end.on ? end.value : null
}

export function SessionBar() {
  const { session, inUse, spells, start, stop, toFront } = useStore()
  const limit = useLimit()
  const waiting = useUnanswered()
  const state = stateOf(session, inUse, spells)
  const live = session.mode === "running"
  const active = live || session.mode === "countdown"
  const toFix = blockers(useStore()).length
  const here = phaseOf(inUse, session.phase)
  const phase = here?.label
  const elapsed = live
    ? `${span((session.now - session.startedAt) / 1000)}${limit ? ` of ${span(limit * 60)}` : ""}`
    : null
  const detail =
    state.look === "idle" && toFix
      ? `${plural(toFix, "thing")} to fix before you can start`
      : state.look === "away" && session.away?.until
        ? `${state.detail}, ${countdown((session.away.until - session.now) / 1000)} left`
        : session.trouble &&
            state.look === "waiting" &&
            !state.front &&
            here?.mark !== "talking"
          ? `${state.detail}. Next try in ${countdown((session.trouble.nextTry - session.now) / 1000)}`
          : state.detail

  return (
    <header className="sticky top-0 z-30 bg-background">
      <div className="grid min-h-14 grid-cols-[1fr_auto] items-center gap-x-4 px-5 max-[760px]:min-h-[72px] max-[760px]:px-3 max-[760px]:py-2">
        <div
          className="flex min-w-0 items-center gap-x-4 max-[760px]:flex-wrap"
          role="status"
        >
          <span
            className={cn(
              "flex items-center gap-2 text-base font-semibold whitespace-nowrap",
              ROLE_TEXT[state.role]
            )}
          >
            <StateIcon look={state.look} className="size-5" />
            {state.word}
          </span>
          <span className="flex min-w-0 items-center gap-x-4 max-[760px]:basis-full">
            <Waiting />
            {live && (
              <span
                className={cn(
                  "truncate font-medium",
                  (detail || waiting) && "max-[760px]:hidden"
                )}
              >
                {phase}
              </span>
            )}
            {detail && (
              <span
                className={cn(
                  "truncate text-muted-foreground",
                  waiting && "max-[760px]:hidden"
                )}
              >
                {detail}
              </span>
            )}
            {elapsed && (
              <span
                className={cn(
                  "whitespace-nowrap text-muted-foreground",
                  (detail || waiting) && "max-[760px]:hidden"
                )}
              >
                {elapsed}
              </span>
            )}
          </span>
        </div>
        <div className="flex items-center gap-2 max-[760px]:col-start-2 max-[760px]:row-start-1 max-[760px]:self-start">
          <Guards />
          {state.front && (
            <Button
              variant="outline"
              className="max-[760px]:hidden"
              onClick={toFront}
            >
              Switch to Tibia
            </Button>
          )}
          {active ? (
            <Tip text="Stops the bot. Your character stays logged in. Cmd .">
              <Button
                variant="outline"
                className="w-20 border-control"
                onClick={stop}
              >
                <Square className="size-3.5 fill-current" /> Stop
              </Button>
            </Tip>
          ) : (
            <Button className="w-20" onClick={start}>
              Start
            </Button>
          )}
        </div>
      </div>
      {active ? (
        <Track track={session.track} now={session.now} limit={limit} line />
      ) : (
        <div className="h-px bg-border" />
      )}
    </header>
  )
}

const ALWAYS = [
  ["Focus", "Keys are only sent while Tibia is in front."],
  [
    "Chat draft",
    "Half-typed text in the chat holds back anything that could send it.",
  ],
  [
    "Pop-ups",
    "A pop-up that blocks the keys is closed with Escape when you are not using the Mac.",
  ],
]
function Guards() {
  const { on, setSwitch } = useStore()
  const Icon = on.relog ? ShieldCheck : ShieldOff
  return (
    <Popover>
      <PopoverTrigger
        render={
          <Button
            variant="ghost"
            className={cn(!on.relog && "text-waiting")}
            aria-label={
              on.relog ? "Guards: all on" : "Guards: Reconnect is off"
            }
          />
        }
      >
        <Icon />{" "}
        {!on.relog && (
          <span className="max-[1000px]:hidden">Reconnect off</span>
        )}
      </PopoverTrigger>
      <PopoverContent align="end" className="w-80 gap-3 p-4">
        <p className="text-muted-foreground">
          Guards stand above the flow. No phase can pause them.
        </p>
        <label className="flex items-start justify-between gap-3">
          <span>
            <span className="font-medium">Reconnect</span>
            <br />
            <span className="text-xs text-muted-foreground">
              Out at 09:55 and back at 10:15 for the server save. Logs in again
              after any other disconnect.
            </span>
          </span>
          <Switch
            checked={on.relog}
            onCheckedChange={(v) => setSwitch("relog", v)}
          />
        </label>
        {ALWAYS.map(([name, text]) => (
          <div key={name}>
            <span className="font-medium">{name}</span>{" "}
            <span className="text-xs text-faint">always on</span>
            <br />
            <span className="text-xs text-muted-foreground">{text}</span>
          </div>
        ))}
      </PopoverContent>
    </Popover>
  )
}
