import { Fragment, type ReactNode, useEffect, useMemo, useState } from "react"
import {
  ArrowLeft,
  ChevronLeft,
  ChevronRight,
  CircleAlert,
  Copy,
} from "lucide-react"
import { toast } from "sonner"
import { cn } from "cn"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group"
import { useMedia } from "@/lib/useMedia"
import {
  type Incident,
  type Line,
  type Past,
  dayWords,
  incidentsOf,
  lengthOf,
  logOf,
  pastOf,
  whenWords,
} from "@/model/history"
import { USUAL_SIZE } from "@/model/screen"
import { clock, plural, thousands } from "@/model/words"
import { MessageList } from "@/parts/Conversation"
import { LinkButton, Section, Tag } from "@/parts/basics"
import { MiniTrack } from "@/parts/Track"
import { Scene } from "@/screen/Scene"
import { reach } from "@/state/live"
import { useStore } from "@/state/store"
import { SessionReport } from "./NowEnded"

/** The running or just ended session first, then the ones before it. */
function useSessions(): Past[] {
  const { session, sessions, bot } = useStore()
  if (!session.track.length) return sessions
  // The real bot names a session after its start.
  const own = pastOf(session, bot ? String(session.track[0].from) : "current")
  return [own, ...sessions.filter((p) => p.start < own.start)]
}
/** Of one session, or all of them. Newest first. */
function useIncidents(sessions: Past[], of?: Past): Incident[] {
  const { bot, incidents } = useStore()
  if (bot)
    return of
      ? // The running session is not in the list the bot gave yet.
        incidents.filter(
          (i) =>
            i.session === of.id ||
            (!of.end && !i.session && i.at >= of.start - 2000)
        )
      : incidents
  return (of ? [of] : sessions).flatMap(incidentsOf).sort((a, b) => b.at - a.at)
}

const TABS = (
  tab: string,
  open: (page: "history", sub: string | null) => void
) => (
  <ToggleGroup
    size="sm"
    variant="outline"
    spacing={0}
    aria-label="History"
    value={[tab]}
    onValueChange={(v) =>
      v.length && open("history", v[0] === "incidents" ? "incidents" : null)
    }
  >
    <ToggleGroupItem value="sessions">Sessions</ToggleGroupItem>
    <ToggleGroupItem value="incidents">Incidents</ToggleGroupItem>
  </ToggleGroup>
)

export function HistoryPage() {
  const { sub, open } = useStore()
  const sessions = useSessions()
  const [kind, id] = (sub ?? "").split("/")
  const all = useIncidents(sessions)
  const session = sessions.find((s) => s.id === kind)
  const incident =
    kind === "incidents" ? all.find((i) => i.id === id) : undefined
  return (
    <div className="mx-auto max-w-[1400px] p-5 max-[760px]:p-3">
      {session ? (
        <OneSession past={session} />
      ) : incident ? (
        <OneIncident incident={incident} all={all} />
      ) : (
        <>
          <div className="mb-5">
            {TABS(kind === "incidents" ? "incidents" : "sessions", open)}
          </div>
          {kind === "incidents" ? (
            <Incidents all={all} />
          ) : (
            <Sessions sessions={sessions} />
          )}
        </>
      )}
    </div>
  )
}

function Sessions({ sessions }: { sessions: Past[] }) {
  const { session, open, bot } = useStore()
  const all = useIncidents(sessions)
  const countOf = (p: Past) =>
    bot ? all.filter((i) => i.session === p.id).length : incidentsOf(p).length
  const narrow = useMedia("(max-width: 759px)")
  const now = session.now
  if (!sessions.length)
    return (
      <p className="text-muted-foreground">
        No sessions yet. They are kept here from now on.
      </p>
    )
  if (narrow)
    return (
      <ul className="border-y border-border">
        {sessions.map((p) => {
          const incidents = countOf(p)
          return (
            <li key={p.id} className="border-b border-border last:border-0">
              <button
                type="button"
                className="w-full py-2.5 text-left hover:bg-card"
                onClick={() => open("history", p.id)}
              >
                <span className="flex items-center gap-2 font-medium">
                  {whenWords(p.start, now)}{" "}
                  {!p.end && <Tag role="working">Running</Tag>}
                </span>
                <span className="block text-muted-foreground">
                  {lengthOf(p, now)} · {thousands(p.runes)} runes
                  {incidents > 0 && ` · ${plural(incidents, "incident")}`}
                </span>
                <MiniTrack past={p} now={now} className="my-1.5" />
                {p.end && (
                  <span className="block text-muted-foreground">{p.why}</span>
                )}
              </button>
            </li>
          )
        })}
      </ul>
    )
  return (
    <table className="w-full border-y border-border text-left">
      <thead className="text-xs text-muted-foreground [&_th]:h-8 [&_th]:pr-5 [&_th]:font-normal">
        <tr>
          <th>Start</th>
          <th>Length</th>
          <th className="w-[26%]">Phases</th>
          <th className="text-right">Runes</th>
          <th className="text-right">Incidents</th>
          <th>Ended because</th>
        </tr>
      </thead>
      <tbody>
        {sessions.map((p) => (
          <tr
            key={p.id}
            onClick={() => open("history", p.id)}
            className="h-11 cursor-pointer border-t border-border hover:bg-card [&_td]:pr-5"
          >
            <td className="whitespace-nowrap">
              <LinkButton
                className="text-foreground"
                onClick={() => open("history", p.id)}
              >
                {whenWords(p.start, now)}
              </LinkButton>
            </td>
            <td className="whitespace-nowrap">{lengthOf(p, now)}</td>
            <td>
              <MiniTrack past={p} now={now} />
            </td>
            <td className="text-right">{thousands(p.runes)}</td>
            <td className="text-right">
              {countOf(p) || <span className="text-faint">none</span>}
            </td>
            <td className="text-muted-foreground">
              {p.end ? p.why : <Tag role="working">Running</Tag>}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}

const Back = ({ to, children }: { to: string | null; children: ReactNode }) => {
  const open = useStore((s) => s.open)
  return (
    <Button
      size="sm"
      variant="ghost"
      className="-ml-2"
      onClick={() => open("history", to)}
    >
      <ArrowLeft /> {children}
    </Button>
  )
}

function OneSession({ past }: { past: Past }) {
  const { session, open, bot } = useStore()
  const [tab, setTab] = useState("happened")
  const incidents = useIncidents([], past)
  return (
    <div className="space-y-6">
      <div>
        <Back to={null}>Sessions</Back>
        <h1 className="mt-2 text-[28px] leading-8 font-semibold text-balance max-[760px]:text-2xl">
          {past.end ? past.why : "Still running"}
        </h1>
        <p className="mt-1.5 text-muted-foreground">
          {whenWords(past.start, session.now)}
          {past.end && ` to ${clock(past.end)}`}, {lengthOf(past, session.now)}.{" "}
          {past.end && past.character}
        </p>
      </div>
      <div className="max-w-4xl">
        <SessionReport past={past} now={session.now} />
      </div>
      <div>
        <ToggleGroup
          size="sm"
          variant="outline"
          spacing={0}
          aria-label="Show"
          value={[tab]}
          onValueChange={(v) => v.length && setTab(v[0])}
        >
          <ToggleGroupItem value="happened">What happened</ToggleGroupItem>
          {past.chat?.length ? (
            <ToggleGroupItem value="chat">Messages</ToggleGroupItem>
          ) : null}
          <ToggleGroupItem value="log">Log</ToggleGroupItem>
        </ToggleGroup>
        <div className="mt-4">
          {tab === "log" ? (
            <Log past={past} />
          ) : tab === "chat" && past.chat?.length ? (
            <MessageList messages={past.chat} className="max-w-3xl" />
          ) : (
            <ol className="space-y-1.5">
              {past.events.toReversed().map((e, i) => {
                const incident =
                  e.kind === "incident" &&
                  // The report is named after the second, and written just after.
                  (incidents.find((x) => x.at === e.at && x.title === e.text) ??
                    (bot &&
                      incidents.find((x) => Math.abs(x.at - e.at) < 2500)))
                return (
                  <li
                    key={i}
                    className="grid grid-cols-[3rem_minmax(0,1fr)] gap-x-2"
                  >
                    <time className="text-muted-foreground">{clock(e.at)}</time>
                    {incident ? (
                      <span className="flex items-start gap-1.5">
                        <CircleAlert
                          className="mt-0.5 size-4 shrink-0 text-waiting"
                          aria-label="Incident"
                        />
                        <LinkButton
                          onClick={() =>
                            open("history", `incidents/${incident.id}`)
                          }
                        >
                          {e.text}
                        </LinkButton>
                      </span>
                    ) : (
                      <span>{e.text}</span>
                    )}
                  </li>
                )
              })}
            </ol>
          )}
        </div>
      </div>
    </div>
  )
}

/** The lines of one session; null while the bot looks them up. */
function useLog(past: Past): Line[] | null {
  const { inUse, session, bot } = useStore()
  const live = !!bot
  // A running session adds lines, but a list that is redrawn every second can't be read.
  const minute = past.end ?? Math.floor(session.now / 60_000)
  const madeUp = useMemo(
    () => (bot ? [] : logOf(past, inUse, past.end ?? session.now)),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [past.id, past.end, minute, live]
  )
  const [told, setTold] = useState<Line[] | null>(null)
  useEffect(() => {
    if (!bot) return
    let wanted = true
    reach(`log/${past.start - 6000}-${(past.end ?? session.now) + 3000}`)
      .then((answer) => answer.json())
      .then(({ lines }: { lines: { at: number; text: string }[] }) => {
        if (!wanted) return
        const kinds = new Map(past.events.map((e) => [e.text, e.kind]))
        setTold(
          lines.map((l) => ({ ...l, kind: kinds.get(l.text) ?? "routine" }))
        )
      })
      .catch((error: Error) => wanted && toast.error(error.message))
    return () => {
      wanted = false
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [past.id, past.end, minute, live])
  return bot ? told : madeUp
}

function Log({ past }: { past: Past }) {
  const [show, setShow] = useState("all")
  const [search, setSearch] = useState("")
  const told = useLog(past)
  const lines = told ?? []
  const shown = lines.filter(
    (l) =>
      (show === "all" || l.kind === show) &&
      l.text.toLowerCase().includes(search.toLowerCase())
  )
  return (
    <div>
      <div className="mb-2 flex flex-wrap items-center gap-2">
        <ToggleGroup
          size="sm"
          variant="outline"
          spacing={0}
          aria-label="Lines"
          value={[show]}
          onValueChange={(v) => v.length && setShow(v[0])}
        >
          <ToggleGroupItem value="all">Everything</ToggleGroupItem>
          <ToggleGroupItem value="phase">Phases</ToggleGroupItem>
          <ToggleGroupItem value="incident">Incidents</ToggleGroupItem>
        </ToggleGroup>
        <Input
          aria-label="Search the log"
          placeholder="Search"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          className="h-7 w-48 border-control bg-field max-[760px]:h-9"
        />
        <Button
          size="sm"
          variant="outline"
          onClick={() =>
            navigator.clipboard
              .writeText(
                shown.map((l) => `${clock(l.at, true)} ${l.text}`).join("\n")
              )
              .then(
                () => toast(`Copied ${shown.length} lines`),
                () => toast("Could not copy")
              )
          }
        >
          <Copy /> Copy
        </Button>
        <span className="ml-auto text-xs text-muted-foreground">
          {thousands(shown.length)} lines
        </span>
      </div>
      <div
        className="max-h-[480px] overflow-auto rounded-sm bg-field p-3 font-mono text-[13px] leading-5"
        tabIndex={0}
        role="log"
        aria-live="off"
      >
        {shown.length ? (
          shown.map((l, i) => (
            <div
              key={i}
              className={cn(
                "flex gap-3 [content-visibility:auto]",
                l.kind === "routine" && "text-muted-foreground",
                l.kind === "incident" && "text-waiting"
              )}
            >
              <span className="shrink-0 text-faint">{clock(l.at, true)}</span>
              {l.text}
            </div>
          ))
        ) : (
          <span className="text-muted-foreground">
            {told ? "No lines like this." : "Looking them up…"}
          </span>
        )}
      </div>
    </div>
  )
}

function Incidents({ all }: { all: Incident[] }) {
  const { seen, see, open, session } = useStore()
  const fresh = all.filter((i) => !seen.includes(i.id))
  if (!all.length)
    return <p className="text-muted-foreground">No incidents. Good.</p>
  const days = [...new Set(all.map((i) => dayWords(i.at, session.now)))]
  return (
    <div className="max-w-3xl space-y-5">
      {fresh.length > 0 && (
        <Button
          size="sm"
          variant="outline"
          onClick={() => see(all.map((i) => i.id))}
        >
          Mark all as seen
        </Button>
      )}
      {days.map((day) => (
        <Section key={day} title={day}>
          <ul className="border-y border-border">
            {all
              .filter((i) => dayWords(i.at, session.now) === day)
              .map((i) => (
                <li key={i.id} className="border-b border-border last:border-0">
                  <button
                    type="button"
                    onClick={() => open("history", `incidents/${i.id}`)}
                    className="flex min-h-12 w-full items-center gap-3 py-1.5 text-left hover:bg-card"
                  >
                    <time className="w-11 text-muted-foreground">
                      {clock(i.at)}
                    </time>
                    <CircleAlert
                      className="size-4 shrink-0 text-waiting"
                      aria-hidden
                    />
                    <span className="min-w-0 flex-1">
                      <span className="block truncate font-medium">
                        {i.title}
                      </span>
                      <span className="block truncate text-xs text-muted-foreground">
                        {[i.phase, i.outcome].filter(Boolean).join(" · ")}
                      </span>
                    </span>
                    {!seen.includes(i.id) && <Tag role="selection">new</Tag>}
                  </button>
                </li>
              ))}
          </ul>
        </Section>
      ))}
      <p className="text-xs text-muted-foreground">The newest 60 are kept.</p>
    </div>
  )
}

function OneIncident({
  incident: i,
  all,
}: {
  incident: Incident
  all: Incident[]
}) {
  const { see, open, session, setup, bot } = useStore()
  const at = all.findIndex((x) => x.id === i.id)
  const go = (by: number) =>
    all[at + by] && open("history", `incidents/${all[at + by].id}`)
  useEffect(() => see([i.id]), [i.id, see])
  useEffect(() => {
    const key = (e: KeyboardEvent) => {
      if (e.metaKey || (e.target as HTMLElement).matches("input, textarea"))
        return
      if (e.key === "j") go(1)
      if (e.key === "k") go(-1)
    }
    window.addEventListener("keydown", key)
    return () => window.removeEventListener("keydown", key)
  })
  return (
    <div className="max-w-5xl">
      <div className="flex items-center justify-between">
        <Back to="incidents">Incidents</Back>
        <div className="flex gap-1">
          <Button
            size="sm"
            variant="ghost"
            disabled={at <= 0}
            onClick={() => go(-1)}
          >
            <ChevronLeft /> Newer
          </Button>
          <Button
            size="sm"
            variant="ghost"
            disabled={at >= all.length - 1}
            onClick={() => go(1)}
          >
            Older <ChevronRight />
          </Button>
        </div>
      </div>
      <h1 className="mt-2 text-[28px] leading-8 font-semibold text-balance max-[760px]:text-2xl">
        {i.title}
      </h1>
      <p className="mt-1.5 text-muted-foreground">
        {[whenWords(i.at, session.now), i.outcome].filter(Boolean).join(" · ")}
      </p>
      <div className="mt-5 grid gap-6 min-[1000px]:grid-cols-[3fr_2fr]">
        <figure>
          {!bot ? (
            <svg
              viewBox={`0 0 ${USUAL_SIZE.w} ${USUAL_SIZE.h}`}
              className="w-full ring-1 ring-border"
              role="img"
              aria-label="The game window at that moment"
            >
              <Scene
                size={USUAL_SIZE}
                setup={setup}
                mana={2310}
                soul={i.soul ?? 0}
                capacity={/refused/.test(i.title) ? 3 : 412}
              />
            </svg>
          ) : i.picture ? (
            <a href={`/api/incident/${i.id}`} target="_blank" rel="noreferrer">
              <img
                src={`/api/incident/${i.id}`}
                alt="The game window at that moment"
                className="w-full ring-1 ring-border"
              />
            </a>
          ) : (
            <p className="bg-field p-5 text-muted-foreground">
              There is no picture of this one.
            </p>
          )}
          <figcaption className="mt-1.5 text-xs text-muted-foreground">
            The game window at {clock(i.at, true)}
          </figcaption>
        </figure>
        <div className="space-y-5">
          <Section title="What it means">
            <p className="text-pretty">{i.means}</p>
          </Section>
          <Section title="What to do">
            <p className="text-pretty">{i.todo}</p>
          </Section>
          <Section title="At that moment">
            <dl className="grid grid-cols-[6rem_1fr] gap-y-1">
              {[
                ["Phase", i.phase],
                ["Mana", i.mana],
                ["Soul", i.soul],
              ].map(([name, value]) => (
                <Fragment key={name}>
                  <dt className="text-muted-foreground">{name}</dt>
                  <dd>
                    {value === null || value === ""
                      ? "not known"
                      : typeof value === "number"
                        ? thousands(value)
                        : value}
                  </dd>
                </Fragment>
              ))}
            </dl>
          </Section>
          {i.session && (
            <LinkButton onClick={() => open("history", i.session)}>
              Show the session
            </LinkButton>
          )}
        </div>
      </div>
    </div>
  )
}
