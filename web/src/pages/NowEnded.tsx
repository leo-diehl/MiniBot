import { Button } from "@/components/ui/button"
import { Section } from "@/parts/basics"
import { Track } from "@/parts/Track"
import { clock, span, thousands } from "@/model/words"
import { useStore } from "@/state/store"
import { EventList } from "./NowRunning"

export function Ended() {
  const { session: s, inUse, draft, start, done } = useStore()
  const end = s.track.at(-1)?.to ?? s.now
  const start_ = s.track[0]?.from ?? s.startedAt
  const times = new Map<string, number>()
  for (const t of s.track)
    times.set(t.label, (times.get(t.label) ?? 0) + (t.to ?? s.now) - t.from)
  return (
    <div className="max-w-4xl space-y-7">
      <header>
        <h1 className="text-[28px] leading-8 font-semibold text-balance max-[760px]:text-2xl">
          {s.ended?.title}
        </h1>
        <p className="mt-1.5 text-muted-foreground">
          Ended {clock(end)}, after {span((end - start_) / 1000)}.{" "}
          {s.ended?.character}
        </p>
        {draft !== inUse && (
          <p className="mt-2 text-selection">
            Your flow edits were not used in this session. They will be in the
            next one.
          </p>
        )}
        <div className="mt-4 flex gap-2">
          <Button onClick={start}>Start again</Button>
          <Button variant="outline" onClick={done}>
            Done
          </Button>
        </div>
      </header>
      <dl className="flex flex-wrap gap-x-12 gap-y-4">
        {[
          ["Runes made", s.runes],
          ["Casts", s.casts],
          ["Mana spent", s.manaSpent],
        ].map(([k, v]) => (
          <div key={k}>
            <dt className="text-xs text-muted-foreground">{k}</dt>
            <dd className="text-[22px] leading-[26px] font-medium">
              {thousands(v as number)}
            </dd>
          </div>
        ))}
      </dl>
      <Section title="Session">
        <Track session={s} />
        <ul className="mt-3 flex flex-wrap gap-x-6 gap-y-1 text-muted-foreground">
          {[...times].map(([label, ms]) => (
            <li key={label}>
              {label} <span className="text-foreground">{span(ms / 1000)}</span>
            </li>
          ))}
        </ul>
      </Section>
      <Section title="What happened">
        <EventList events={s.events.toReversed()} />
      </Section>
    </div>
  )
}
