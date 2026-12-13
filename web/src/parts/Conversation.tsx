/** What people write to you in the game: in the bar of every page, on Now, under Listening and in History. */

import { useEffect, useRef, useState } from "react"
import { MessageCircle } from "lucide-react"
import { toast } from "sonner"
import { cn } from "cn"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { useMedia } from "@/lib/useMedia"
import {
  type Heard,
  type Unanswered,
  counts,
  ignoring,
  talkOf,
  unansweredBy,
} from "@/model/chat"
import { phaseOf } from "@/model/flow"
import { secondsUntil } from "@/model/quick"
import { readingsOf } from "@/model/session"
import { clock, span, stopwatch } from "@/model/words"
import { GameView } from "@/screen/GameView"
import { Scene } from "@/screen/Scene"
import { useStore } from "@/state/store"
import { LinkButton, Tag } from "./basics"
import { Choice } from "./Choice"

/** No name can look like this. */
const NEARBY = "*"

/** "Tarn Hollis", "Tarn Hollis and Wick Amber", "Tarn Hollis and 2 more" */
const who = ([first, ...more]: string[]) =>
  more.length === 1
    ? `${first} and ${more[0]}`
    : more.length
      ? `${first} and ${more.length} more`
      : first
const waits = (names: string[]) =>
  `${who(names)} ${names.length > 1 ? "are" : "is"} waiting`

/** Who waits for your answer, unless nobody listens or the names don't count. */
export function useUnanswered() {
  const { session, setup, on } = useStore()
  return on.listen ? unansweredBy(session, setup.ignoreNames) : null
}
export const waitingWords = (u: Unanswered | null) =>
  u ? waits(u.names) : null

/** In the bar at the top, on every page. */
export function Waiting() {
  const { session, go, page } = useStore()
  const waiting = useUnanswered()
  if (!waiting) return null
  return (
    <button
      type="button"
      onClick={() => {
        go("now")
        document
          .getElementById("conversation")
          ?.scrollIntoView({ block: "start" })
      }}
      title={page === "now" ? undefined : "Show the conversation"}
      className="flex min-w-0 items-center gap-2 font-medium text-waiting max-[760px]:min-h-8"
    >
      <MessageCircle className="size-4 shrink-0" aria-hidden />
      <span className="truncate">{waits(waiting.names)}</span>
      <span className="shrink-0 tabular-nums" aria-hidden>
        {stopwatch((session.now - waiting.since) / 1000)}
      </span>
    </button>
  )
}

function useIgnore() {
  const { setup, setSetup } = useStore()
  return (name: string) => {
    const before = setup.ignoreNames
    setSetup({ ignoreNames: ignoring(before, name) })
    toast(`${name} is ignored`, {
      action: {
        label: "Undo",
        onClick: () => setSetup({ ignoreNames: before }),
      },
      duration: 10_000,
    })
  }
}

/** The messages, the newest last. What one person writes in a row stands together. */
export function MessageList({
  messages,
  choose,
  className,
}: {
  messages: Heard[]
  /** With "Ignore" for each person. */
  choose?: boolean
  className?: string
}) {
  const names = useStore((s) => s.setup.ignoreNames)
  const ignore = useIgnore()
  const list = useRef<HTMLOListElement>(null)
  const newest = messages.at(-1)?.at
  useEffect(() => {
    list.current?.scrollTo(0, list.current.scrollHeight)
  }, [newest])
  const turns: Heard[][] = []
  for (const m of messages) {
    const last = turns.at(-1)?.at(-1)
    if (
      last?.name === m.name &&
      last.private === m.private &&
      m.at - last.at < 300_000
    )
      turns.at(-1)!.push(m)
    else turns.push([m])
  }
  return (
    <ol
      ref={list}
      aria-label="Messages"
      tabIndex={0}
      className={cn("space-y-3 overflow-y-auto", className)}
    >
      {turns.map((turn) => {
        const m = turn[0]
        return (
          <li key={`${m.at}${m.name}${m.text}`}>
            <div className="flex items-baseline gap-2">
              <span className={cn("font-medium", !m.mine && "text-waiting")}>
                {m.mine ? "You" : m.name}
              </span>
              {m.staff && <Tag role="needs">gamemaster</Tag>}
              <span className="text-xs text-muted-foreground">
                {m.private ? "privately" : "nearby"}
              </span>
              {choose &&
                !m.mine &&
                (counts(m.name, names) ? (
                  <LinkButton
                    className="text-xs max-[760px]:-my-3 max-[760px]:px-2 max-[760px]:py-3"
                    aria-label={`Ignore ${m.name}`}
                    onClick={() => ignore(m.name)}
                  >
                    Ignore
                  </LinkButton>
                ) : (
                  <span className="text-xs text-faint">ignored</span>
                ))}
              <time className="ml-auto text-xs text-muted-foreground">
                {clock(m.at)}
              </time>
            </div>
            {turn.map((x, i) => (
              <p key={i} className="[overflow-wrap:anywhere]">
                {x.text}
              </p>
            ))}
          </li>
        )
      })}
    </ol>
  )
}

/** On Now, above everything else: while somebody waits, and for a while after your answer. */
export function Conversation() {
  const { session, inUse, noAnswer, goOn, logOut, open, on } = useStore()
  const waiting = useUnanswered()
  const ignore = useIgnore()
  const narrow = useMedia("(max-width: 759px)")
  const [watching, setWatching] = useState(false)
  const [leaving, setLeaving] = useState(false)
  const talk = talkOf(session)
  const last = talk.at(-1)
  // The bot stands still for it, until it is over.
  const paused = phaseOf(inUse, session.phase)?.mark === "talking"
  const answered =
    on.listen && (paused || (last?.mine && session.now - last.at < 5 * 60_000))
  if (!last || (!waiting && !answered)) return null
  const readings = readingsOf(session, inUse)
  const left = !paused
    ? null
    : waiting
      ? secondsUntil(inUse, "no_answer", readings.unanswered_minutes)
      : secondsUntil(inUse, "quiet", readings.quiet_minutes)
  const then = waiting
    ? !paused
      ? "The bot goes on working."
      : left === null
        ? "The bot waits for you."
        : `Without an answer it logs out in ${stopwatch(left)}.`
    : !paused
      ? null
      : left === null
        ? "The bot waits."
        : `The bot goes on in ${stopwatch(left)}, if nobody writes.`
  const since = (session.now - (waiting?.since ?? last.at)) / 1000
  return (
    <section
      id="conversation"
      aria-label="Conversation"
      className={cn(
        "border-l-3 py-1 pl-4",
        waiting ? "border-waiting" : "border-border"
      )}
    >
      <div className="flex items-baseline justify-between gap-3">
        <div role="status">
          <h1
            className={cn("text-lg font-semibold", waiting && "text-waiting")}
          >
            {waiting
              ? waits(waiting.names)
              : last.mine
                ? "You answered"
                : "Nobody waits for an answer"}
          </h1>
        </div>
        <span className="shrink-0 text-muted-foreground tabular-nums">
          {waiting ? stopwatch(since) : `${span(since)} ago`}
        </span>
      </div>
      <MessageList messages={talk} className="mt-3 max-h-72" />
      {!session.away && <AnswerForm talk={talk} />}
      {(waiting || paused) && (
        <div className="mt-3 flex flex-wrap items-center gap-2">
          {leaving ? (
            <>
              <span>End the session and log out?</span>
              <Button
                size="sm"
                variant="outline"
                className="border-needs text-needs max-[760px]:h-11"
                onClick={logOut}
              >
                Log out
              </Button>
              <Button
                size="sm"
                variant="ghost"
                className="max-[760px]:h-11"
                onClick={() => setLeaving(false)}
              >
                Cancel
              </Button>
            </>
          ) : (
            <>
              <Button
                size="sm"
                variant="outline"
                className="max-[760px]:h-11"
                onClick={paused ? goOn : noAnswer}
              >
                {paused ? "Go on now" : "No answer needed"}
              </Button>
              <Button
                size="sm"
                variant="outline"
                className="max-[760px]:h-11"
                onClick={() => setLeaving(true)}
              >
                Log out…
              </Button>
            </>
          )}
          {waiting?.names.map((name) => (
            <Button
              key={name}
              size="sm"
              variant="ghost"
              className="max-w-full max-[760px]:h-11"
              onClick={() => ignore(name)}
            >
              <span className="truncate">Ignore {name}</span>
            </Button>
          ))}
        </div>
      )}
      <p className="mt-3 flex flex-wrap gap-x-4 gap-y-1 text-muted-foreground">
        {then && <span className="tabular-nums">{then}</span>}
        <LinkButton onClick={() => open("activities", "listen")}>
          All messages
        </LinkButton>
        {narrow && (
          <LinkButton
            aria-expanded={watching}
            onClick={() => setWatching(!watching)}
          >
            {watching ? "Hide the game" : "Show the game"}
          </LinkButton>
        )}
      </p>
      {narrow && watching && <Game />}
    </section>
  )
}

/** Writes your answer in the game. The box keeps it until it is really sent. */
function AnswerForm({ talk }: { talk: Heard[] }) {
  const { session, answer } = useStore()
  const [text, setText] = useState("")
  const [chosen, setChosen] = useState<string | null>(null)
  const [asking, setAsking] = useState(false)
  const [id, setId] = useState<number | null>(null)
  const theirs = talk.filter((m) => !m.mine)
  const names = [...new Set(theirs.map((m) => m.name))]
  const last = theirs.at(-1)
  const to = chosen ?? (last?.private ? last.name : NEARBY)
  const found = session.answer?.id === id ? session.answer : null
  if (found?.state === "sent") {
    setId(null)
    setText("")
  }
  const busy = asking || found?.state === "sending"
  const send = async (erase = false) => {
    if (busy || !text.trim()) return
    setAsking(true)
    setId(await answer(text, to === NEARBY ? null : to, erase))
    setAsking(false)
  }
  return (
    <form
      className="mt-4"
      onSubmit={(e) => {
        e.preventDefault()
        void send()
      }}
    >
      <div className="flex flex-wrap items-center gap-2">
        <Choice
          label="Answer to"
          className="w-56 max-w-full max-[760px]:w-full"
          value={to}
          onChange={setChosen}
          options={[
            { value: NEARBY, label: "Everybody nearby" },
            ...names.map((name) => ({ value: name, label: `Only ${name}` })),
          ]}
        />
        <div className="flex min-w-60 flex-1 gap-2">
          <Input
            aria-label="Your answer"
            placeholder="Your answer"
            value={text}
            maxLength={200}
            autoComplete="off"
            enterKeyHint="send"
            readOnly={busy}
            onChange={(e) => setText(e.target.value)}
            className="h-8 flex-1 border-control bg-field max-[760px]:h-11"
          />
          <Button
            type="submit"
            size="sm"
            className="h-8 max-[760px]:h-11"
            disabled={busy || !text.trim()}
          >
            {busy ? "Sending…" : "Send"}
          </Button>
        </div>
      </div>
      {found?.state === "failed" && (
        <p role="alert" className="mt-2 text-needs">
          Not sent. {found.why}
          {found.draft
            ? `: “${found.draft}” `
            : /[.?]$/.test(found.why ?? "")
              ? ""
              : "."}
          {found.draft && (
            <LinkButton onClick={() => void send(true)}>
              Erase it and send mine
            </LinkButton>
          )}
        </p>
      )}
    </form>
  )
}

function Game() {
  const { bot, size, setup, session: s } = useStore()
  return (
    <div className="mt-2">
      <GameView
        size={size}
        scene={
          bot ? undefined : (
            <Scene
              size={size}
              setup={setup}
              mana={Math.floor(s.mana)}
              soul={Math.floor(s.soul)}
              capacity={s.capacity}
            />
          )
        }
      />
    </div>
  )
}
