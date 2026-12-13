import { cn } from "cn"
import type { Past } from "@/model/history"
import type { Segment } from "@/model/session"
import { clock, span } from "@/model/words"
import { Tip } from "./basics"

/** Each phase keeps one pattern; colour still only says "now" or "before". */
const LOOK: Record<string, string> = {
  runemaking: "bg-[#78908b]",
  low_soul: "bg-[#48565a]",
  restocking: "bg-[#b9c7c3]",
  winding_down: "bg-[#5d6250]",
  no_blanks: "bg-[#4f4a44]",
  talking: "bg-[#8a7650]",
  away: "bg-[repeating-linear-gradient(90deg,#48565a_0_2px,transparent_2px_5px)]",
}

/** The session's phases over time. `line` is the 3-point version under the session bar. */
export function Track({
  track,
  now: time,
  over,
  limit,
  line,
}: {
  track: Segment[]
  now: number
  over?: boolean
  limit?: number | null
  line?: boolean
}) {
  if (!track.length) return null
  const start = track[0].from
  const now = over ? (track.at(-1)!.to ?? time) : time
  const end = over || !limit ? now : Math.max(now, start + limit * 60_000)
  const at = (ms: number) => ((ms - start) / Math.max(1, end - start)) * 100
  const bars = track.map((t, i) => {
    const to = t.to ?? now
    const current = !t.to && !over
    const bar = (
      <span
        key={i}
        tabIndex={line ? undefined : 0}
        aria-label={
          line
            ? undefined
            : `${t.label}, ${clock(t.from)} to ${t.to ? clock(t.to) : "now"}`
        }
        className={cn(
          "absolute inset-y-0 border-r border-background",
          current ? "bg-working" : (LOOK[t.phase] ?? "bg-[#5a6b6f]")
        )}
        style={{
          left: `${at(t.from)}%`,
          width: `max(2px, ${at(to) - at(t.from)}%)`,
        }}
      >
        {!line && at(to) - at(t.from) > 13 && (
          <span
            className={cn(
              "absolute inset-0 truncate px-1.5 text-[11px] leading-7 font-medium",
              current || t.phase === "runemaking"
                ? "text-background"
                : "text-foreground"
            )}
          >
            {t.label}
          </span>
        )}
      </span>
    )
    return line ? (
      bar
    ) : (
      <Tip
        key={i}
        text={
          <>
            {t.label}
            <br />
            {clock(t.from)} to {t.to ? clock(t.to) : "now"} ·{" "}
            {span((to - t.from) / 1000)}
          </>
        }
      >
        {bar}
      </Tip>
    )
  })
  if (line)
    return (
      <div className="relative h-[3px] overflow-hidden bg-field" aria-hidden>
        {bars}
      </div>
    )
  return (
    <div>
      <div className="relative h-7 overflow-hidden rounded-sm bg-field ring-1 ring-border">
        {bars}
      </div>
      <div className="relative mt-1 h-4 text-xs text-muted-foreground">
        <span className="absolute left-0">{clock(start)}</span>
        {!over && at(now) > 12 && at(now) < 86 && (
          <span
            className="absolute -translate-x-1/2 text-foreground"
            style={{ left: `${at(now)}%` }}
          >
            {clock(now)}
          </span>
        )}
        <span className="absolute right-0">{clock(end)}</span>
      </div>
    </div>
  )
}

/** The small one, for a row in History. */
export function MiniTrack({
  past,
  now,
  className,
}: {
  past: Past
  now: number
  className?: string
}) {
  return (
    <div className={cn("overflow-hidden rounded-xs [&>div]:h-2.5", className)}>
      <Track track={past.track} now={now} over={!!past.end} line />
    </div>
  )
}
