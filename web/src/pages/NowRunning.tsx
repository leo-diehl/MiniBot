import { useState } from "react"
import { ArrowRight, CircleAlert, RotateCw } from "lucide-react"
import { cn } from "cn"
import { Button } from "@/components/ui/button"
import { Switch } from "@/components/ui/switch"
import {
  castWords,
  ANY,
  exitsOf,
  phaseOf,
  rulesFrom,
  skippedBecause,
  PAUSABLE,
  has,
  spellOf,
} from "@/model/flow"
import {
  type Happened,
  MANA_FULL,
  readingsOf,
  sensorsIn,
  stateOf,
  unreadFor,
} from "@/model/session"
import { capital, clock, countdown, span, thousands } from "@/model/words"
import { useStore } from "@/state/store"
import { type ActivityLine, useActivities } from "@/state/useActivities"
import { Bar, LinkButton, Reading, Section, StateIcon } from "@/parts/basics"
import { Conversation } from "@/parts/Conversation"
import { RuleWords, targetName } from "@/parts/RuleLine"
import { useLimit } from "@/parts/SessionBar"
import { Track } from "@/parts/Track"

export function Running() {
  return (
    <div className="@container">
      <Problem />
      <div className="grid gap-x-10 gap-y-6 @min-[900px]:grid-cols-[62fr_38fr]">
        <div className="flex min-w-0 flex-col gap-6">
          <Conversation />
          <PhaseNow />
          <WaysOut />
          <SessionTrack />
          <div className="max-[1000px]:hidden">
            <WhatHappened />
          </div>
        </div>
        <div className="flex min-w-0 flex-col gap-6">
          <Readings />
          <Activities />
          <div className="min-[1001px]:hidden">
            <WhatHappened />
          </div>
        </div>
      </div>
    </div>
  )
}

function Problem() {
  const { session: s, inUse, spells, tryNow, open } = useStore()
  const state = stateOf(s, inUse, spells)
  if (state.look !== "needs") return null
  const t = s.trouble
  const since = t?.since ?? s.soulSeen?.at ?? s.enteredAt
  const unreadableEnd = rulesFrom(inUse, s.phase).find((r) =>
    r.when.some((c) => c.op === "unreadable")
  )
  return (
    <section role="alert" className="mb-6 border-l-3 border-needs py-1 pl-4">
      <h1 className="flex items-center gap-2 text-lg font-semibold text-needs">
        <StateIcon look="needs" />
        {t ? t.title : "Soul can't be read"}
      </h1>
      <p className="mt-0.5 text-muted-foreground">
        Since {clock(since)}, {span((s.now - since) / 1000)} ago
      </p>
      <div className="mt-3 flex flex-wrap items-center gap-3">
        {t ? (
          <>
            <span>Tries again in {countdown((t.nextTry - s.now) / 1000)}.</span>
            <Button size="sm" variant="outline" onClick={tryNow}>
              <RotateCw /> Try now
            </Button>
          </>
        ) : (
          <span>
            The bot can't fix this.
            {unreadableEnd &&
              ` If it lasts, the session ends by itself in ${countdown(600 - unreadFor(s))}.`}
          </span>
        )}
      </div>
      <ul className="mt-3 space-y-1">
        {t ? (
          t.check.map((c) => (
            <li
              key={c.text}
              className={cn(
                "flex items-center gap-2",
                !c.suspect && "text-muted-foreground"
              )}
            >
              {c.suspect ? (
                <CircleAlert
                  className="size-4 text-needs"
                  aria-label="Most likely"
                />
              ) : (
                <span className="w-4 text-center" aria-hidden>
                  ·
                </span>
              )}
              {c.text}
            </li>
          ))
        ) : (
          <>
            <li className="flex items-center gap-2">
              <CircleAlert
                className="size-4 text-needs"
                aria-label="Most likely"
              />
              Is something covering the soul number, or did the game window
              move?
            </li>
            <li>
              <LinkButton onClick={() => open("screen", "soul")}>
                Check the soul area
              </LinkButton>
            </li>
          </>
        )}
      </ul>
    </section>
  )
}

function PhaseNow() {
  const {
    session: s,
    inUse,
    spells,
    go,
    toFront,
    on,
    logIn,
    restartTibia,
  } = useStore()
  const phase = phaseOf(inUse, s.phase)!
  const spell = spells.find((x) => x.id === spellOf(phase))
  const state = stateOf(s, inUse, spells)
  const paused = PAUSABLE.filter((a) => on[a.id] && !has(phase, a.id))
  // undefined: not read yet, null: cannot be read.
  const mana = s.readings
    ? (s.readings.mana as number | null | undefined)
    : s.mana
  const stay = (phase.minStay ?? 0) - (s.now - s.enteredAt) / 1000
  return (
    <section>
      <div className="flex items-start justify-between gap-4">
        <h1 className="text-[28px] leading-8 font-semibold max-[760px]:text-2xl max-[760px]:leading-7">
          {phase.label}
        </h1>
        <LinkButton
          className="mt-1.5 shrink-0"
          onClick={() => go("flow", { phase: phase.id })}
        >
          Show in flow
        </LinkButton>
      </div>
      <p className="mt-1 text-muted-foreground">
        for {span((s.now - s.enteredAt) / 1000)} · {s.reason}
      </p>
      {state.look === "waiting" && state.front && (
        <div className="mt-3 flex flex-wrap items-center gap-x-3 gap-y-2">
          <span className="flex items-start gap-2 text-waiting">
            <StateIcon look="waiting" className="mt-0.5" />
            Nothing is cast or eaten now. Reading and session time go on.
          </span>
          <Button
            size="sm"
            variant="outline"
            className="min-[760px]:hidden"
            onClick={toFront}
          >
            Switch to Tibia
          </Button>
        </div>
      )}
      {state.look === "away" && (
        <>
          <p className="mt-3 flex items-center gap-2 text-waiting">
            <StateIcon look="away" />
            {on.relog
              ? "Out of the game. The bot logs in by itself and goes on in this phase."
              : "Out of the game. Reconnect is off, so the bot waits until you log in."}
          </p>
          <div className="mt-2 flex flex-wrap gap-2">
            <Button
              size="sm"
              variant="outline"
              className="max-[760px]:h-11"
              onClick={logIn}
            >
              Log in now
            </Button>
            <Button
              size="sm"
              variant="outline"
              className="max-[760px]:h-11"
              onClick={restartTibia}
            >
              Restart Tibia
            </Button>
          </div>
        </>
      )}
      <div className="mt-4">
        {!spell ? (
          <p className="text-muted-foreground">No spell in this phase</p>
        ) : (
          <>
            <div className="flex items-baseline gap-2">
              <span className="font-medium">{spell.name}</span>
              <kbd className="rounded-sm border border-border px-1.5 font-mono text-xs leading-5 text-muted-foreground">
                {spell.hotkey}
              </kbd>
              {!on.cast && (
                <span className="text-waiting">Casting is switched off</span>
              )}
            </div>
            {spell.mana && mana == null ? (
              <p className="mt-2 text-waiting">
                {mana === null ? "Mana can't be read" : "Reading mana…"}
              </p>
            ) : spell.mana && mana != null ? (
              <div className="mt-2 flex items-center gap-4">
                <span className="w-40 shrink-0">
                  Mana {thousands(mana)}
                  {mana >= spell.mana
                    ? ", ready"
                    : ` / ${thousands(spell.mana)}`}
                </span>
                <Bar
                  value={mana}
                  max={Math.max(spell.mana * 1.25, Math.min(MANA_FULL, mana))}
                  mark={spell.mana}
                  className="h-2"
                />
              </div>
            ) : (
              <p className="mt-2">
                {spell.every && s.castAt
                  ? `Next cast in ${countdown(spell.every - (s.now - s.castAt) / 1000)}`
                  : capital(castWords(spell))}
              </p>
            )}
            <p
              className={cn(
                "mt-2",
                s.trouble ? "text-needs" : "text-muted-foreground"
              )}
            >
              {s.trouble
                ? `The game refused the last cast. Next try in ${countdown((s.trouble.nextTry - s.now) / 1000)}`
                : s.castAt
                  ? (s.confirming ?? s.now - s.castAt < 2000)
                    ? "Cast just now · checking that mana drops"
                    : `Last cast ${span((s.now - s.castAt) / 1000)} ago${spell.mana ? " · confirmed" : ""}`
                  : "Nothing cast yet"}
            </p>
          </>
        )}
        {has(phase, "restock") && (
          <p className="mt-2">
            Restocking: moving finished runes to the deposit
          </p>
        )}
        {paused.length > 0 && (
          <p className="mt-2 text-muted-foreground">
            Not in this phase: {paused.map((a) => a.label).join(", ")}
          </p>
        )}
        {stay > 0 && (
          <p className="mt-2 text-muted-foreground">
            Stays at least {phase.minStay} s, {countdown(stay)} left
          </p>
        )}
      </div>
    </section>
  )
}

function WaysOut() {
  const { session, inUse, on, go } = useStore()
  const exits = exitsOf(inUse, session.phase).filter(
    (r) => !r.off && !skippedBecause(inUse, r, on)
  )
  const hidden = exitsOf(inUse, session.phase).length - exits.length
  return (
    <Section
      title="Ways out"
      aside={
        <span className="text-xs text-muted-foreground">
          checked in this order
        </span>
      }
    >
      <ul className="border-y border-border">
        {exits.map((r) => (
          <li key={r.id} className="border-b border-border last:border-0">
            <button
              type="button"
              onClick={() => go("flow", { rule: r.id })}
              className="grid min-h-9 w-full grid-cols-[3rem_minmax(0,1fr)_10rem] items-center gap-x-3 py-1.5 text-left hover:bg-card max-[760px]:min-h-11 max-[760px]:grid-cols-[2.6rem_minmax(0,1fr)]"
            >
              <span className="text-xs text-muted-foreground">
                {r.from === ANY ? "any " : ""}
                {rulesFrom(inUse, r.from).indexOf(r) + 1}
              </span>
              <RuleWords rule={r} flow={inUse} live={session} />
              <span className="flex items-center gap-1.5 text-muted-foreground max-[760px]:col-start-2">
                <ArrowRight className="size-3.5 shrink-0" aria-hidden />
                <span className="truncate">{targetName(inUse, r)}</span>
              </span>
            </button>
          </li>
        ))}
        {!exits.length && (
          <li className="py-2 text-muted-foreground">
            Nothing leads out of this phase. It runs until you press Stop.
          </li>
        )}
      </ul>
      {hidden > 0 && (
        <p className="mt-1.5 text-xs text-muted-foreground">
          {hidden} more {hidden === 1 ? "is" : "are"} off or skipped
        </p>
      )}
    </Section>
  )
}

function SessionTrack() {
  const session = useStore((s) => s.session)
  return (
    <Section
      title="Session"
      aside={
        <span className="text-muted-foreground">
          {session.runes} runes · {thousands(session.manaSpent)} mana
        </span>
      }
    >
      <Track track={session.track} now={session.now} limit={useLimit()} />
    </Section>
  )
}

function Readings() {
  const { session: s, inUse, on, spells } = useStore()
  const needed = sensorsIn(inUse, s.phase, spells)
  const seen = readingsOf(s, inUse)
  type Id = "soul" | "blanks" | "capacity" | "finished_runes"
  const status = (id: Id) =>
    (id === "soul" && !s.soulReadable) || (id in seen && seen[id] === null)
      ? ("unreadable" as const)
      : ("ok" as const)
  // The real bot leaves out what it does not look at.
  const read = (id: Id, fake: "ok" | "unreadable" | "not_now") =>
    !s.readings ? fake : id in seen ? status(id) : ("not_now" as const)
  const last =
    s.soulSeen && !s.soulReadable
      ? `last ${s.soulSeen.value}, ${span((s.now - s.soulSeen.at) / 1000)} ago`
      : undefined
  const note = (how: string) =>
    on.restock
      ? `Not ${how} in this phase.`
      : `Only ${how} while Restocking is on.`
  const counted = on.restock ? ("ok" as const) : ("not_now" as const)
  return (
    <Section title="Readings">
      <div className="grid grid-cols-2 gap-x-6 gap-y-4">
        <Reading
          label="Soul"
          value={s.soul}
          read={read("soul", needed.has("soul") ? status("soul") : "not_now")}
          lastSeen={last}
        />
        <Reading
          label="Blank runes"
          value={s.blanks}
          read={read("blanks", counted)}
          note={note("counted")}
        />
        <Reading
          label="Free capacity"
          value={s.capacity}
          read={read("capacity", counted)}
          note={note("read")}
        />
        <Reading
          label="Finished runes"
          value={s.finished}
          read={read("finished_runes", counted)}
          note={note("counted")}
        />
      </div>
    </Section>
  )
}

function Activities() {
  const { on, setSwitch, open } = useStore()
  const [more, setMore] = useState(false)
  const rows = useActivities().filter((r) => r.key && r.key !== "relog")
  // What needs you first, then what runs, then what waits for another phase.
  const rank = (r: ActivityLine) =>
    r.role === "needs" ? 0 : r.status === "Paused in this phase" ? 2 : 1
  const runs = rows.filter((r) => on[r.key!]).sort((a, b) => rank(a) - rank(b))
  const off = rows.filter((r) => !on[r.key!])
  const row = (r: ActivityLine) => (
    <li
      key={r.id}
      className="grid min-h-9 grid-cols-[6.5rem_minmax(0,1fr)_auto] items-center gap-x-3 max-[760px]:min-h-11"
    >
      <LinkButton
        className="text-foreground"
        onClick={() => open("activities", r.id)}
      >
        {r.label}
      </LinkButton>
      <span
        title={r.status}
        className={cn(
          "truncate",
          r.role === "needs" ? "text-needs" : "text-muted-foreground"
        )}
      >
        {r.status}
      </span>
      <Switch
        aria-label={r.label}
        checked={on[r.key!]}
        onCheckedChange={(v) => setSwitch(r.key!, v)}
      />
    </li>
  )
  return (
    <Section title="Activities">
      <ul>{runs.map(row)}</ul>
      {off.length > 0 && (
        <button
          type="button"
          aria-expanded={more}
          onClick={() => setMore(!more)}
          className="min-h-9 text-muted-foreground hover:text-foreground"
        >
          {more ? "Hide the ones that are off" : `${off.length} off`}
        </button>
      )}
      {more && <ul>{off.map(row)}</ul>}
    </Section>
  )
}

export function EventList({ events }: { events: Happened[] }) {
  return (
    <ol className="space-y-1.5">
      {events.map((e, i) => (
        <li
          key={`${e.at}${i}`}
          className="grid grid-cols-[3rem_minmax(0,1fr)] gap-x-2"
        >
          <time className="text-muted-foreground">{clock(e.at)}</time>
          <span
            className={cn(e.kind === "incident" && "flex items-start gap-1.5")}
          >
            {e.kind === "incident" && (
              <CircleAlert
                className="mt-0.5 size-4 shrink-0 text-waiting"
                aria-label="Incident"
              />
            )}
            {e.text}
          </span>
        </li>
      ))}
    </ol>
  )
}

function WhatHappened() {
  const events = useStore((s) => s.session.events)
  const [all, setAll] = useState(false)
  return (
    <Section title="What happened">
      <EventList events={all ? events : events.slice(0, 5)} />
      {events.length > 5 && (
        <LinkButton className="mt-2" onClick={() => setAll(!all)}>
          {all ? "Show less" : "All of this session"}
        </LinkButton>
      )}
    </Section>
  )
}
