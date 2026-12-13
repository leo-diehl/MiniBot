import { useState } from "react"
import { Check, CircleAlert, Info } from "lucide-react"
import { cn } from "cn"
import { Button } from "@/components/ui/button"
import { Switch } from "@/components/ui/switch"
import { LinkButton, Section } from "@/parts/basics"
import { QuickChoices } from "@/parts/QuickChoices"
import { unusedPhases } from "@/model/flow"
import { lengthOf, whenWords } from "@/model/history"
import { plural, thousands } from "@/model/words"
import { blockers, useStore } from "@/state/store"
import { useActivities } from "@/state/useActivities"

export function Start() {
  const store = useStore()
  const { session, start, stop, go, open, on, setSwitch, size, bot } = store
  const [showAll, setShowAll] = useState(false)
  const fixes = blockers(store)
  const unused = unusedPhases(store.draft, on).size
  const last = store.sessions.find((p) => p.end)
  const side = useActivities().filter(
    (a) => a.key && a.key !== "cast" && a.key !== "restock"
  )
  if (session.mode === "countdown")
    return (
      <div
        className="flex min-h-[60vh] flex-col items-center justify-center text-center"
        role="status"
      >
        <div className="text-[72px] leading-[72px] font-semibold">
          {session.count}
        </div>
        <p className="mt-4 text-lg">
          Switch to Tibia. The bot starts in {session.count}.
        </p>
        <Button variant="outline" className="mt-6" onClick={stop}>
          Stop
        </Button>
      </div>
    )
  const flowFine = !fixes.some((f) => f.page === "flow")
  const passed = [
    "macOS permissions: MiniBot may see the screen and press keys",
    `Tibia found, ${size.w} × ${size.h}`,
    ...(fixes.some((f) => f.page === "screen")
      ? []
      : ["Read just now: mana 1,240, soul 100, blank runes 40"]),
    ...(flowFine ? ["Flow has no problems"] : []),
    "Work bag, deposit and supply found",
  ]
  return (
    <div className="@container">
      <div className="grid gap-x-12 gap-y-8 @min-[900px]:grid-cols-[1fr_1fr]">
        <div className="space-y-7">
          <header>
            <h1 className="text-[28px] leading-8 font-semibold max-[760px]:text-2xl">
              {fixes.length
                ? `${plural(fixes.length, "thing")} to fix before you can start`
                : "Ready to start"}
            </h1>
            {!fixes.length && (
              <p className="mt-1.5 text-muted-foreground">
                You have 5 seconds to switch to Tibia.
              </p>
            )}
            <Button className="mt-4 h-9 px-6" onClick={start}>
              Start
            </Button>
          </header>
          <Section title="Checks">
            <ul className="space-y-2">
              {fixes.map((f, i) => (
                <li
                  key={f.text}
                  className="flex flex-wrap items-center gap-x-3 gap-y-1"
                >
                  <CircleAlert
                    className="size-4 text-needs"
                    aria-label="Blocks Start"
                  />
                  <span>{f.text}</span>
                  {f.page && f.action && (
                    <Button
                      size="sm"
                      variant="outline"
                      data-fix={i === 0 ? "" : undefined}
                      onClick={() =>
                        f.sub ? open(f.page!, f.sub) : go(f.page!)
                      }
                    >
                      {f.action}
                    </Button>
                  )}
                </li>
              ))}
              {!!bot?.otherSizes.length && (
                <li className="flex items-start gap-3 text-muted-foreground">
                  <Info className="mt-1 size-4 shrink-0" aria-hidden />
                  <span>
                    Tibia's window has a new size. Your areas for{" "}
                    {bot.otherSizes
                      .map((s) => s.replace("x", " × "))
                      .join(", ")}{" "}
                    are kept: they are back as soon as the window has that size
                    again. Or check them once for this one.
                  </span>
                </li>
              )}
              {!on.cast && (
                <li className="flex flex-wrap items-center gap-x-3 gap-y-1 text-muted-foreground">
                  <Info className="size-4 shrink-0" aria-hidden />
                  Casting is off: no spell is cast.
                  <LinkButton onClick={() => open("activities", "cast")}>
                    Show
                  </LinkButton>
                </li>
              )}
              {!on.restock && unused > 0 && (
                <li className="flex items-center gap-3 text-muted-foreground">
                  <Info className="size-4 shrink-0" aria-hidden />
                  Restocking is off, so {plural(unused, "phase")} of your flow{" "}
                  {unused === 1 ? "is" : "are"} not used.
                </li>
              )}
              {bot ? (
                !fixes.length && (
                  <li className="flex items-center gap-3 text-muted-foreground">
                    <Check className="size-4 text-working" aria-hidden />
                    Everything that is switched on is set up
                  </li>
                )
              ) : (
                <li className="flex items-center gap-3">
                  <Check className="size-4 text-working" aria-hidden />
                  <span className="text-muted-foreground">
                    {passed.length} checks are fine
                  </span>
                  <LinkButton
                    aria-expanded={showAll}
                    onClick={() => setShowAll(!showAll)}
                  >
                    {showAll ? "Hide" : "Show"}
                  </LinkButton>
                </li>
              )}
              {showAll &&
                passed.map((p) => (
                  <li key={p} className="pl-7 text-muted-foreground">
                    {p}
                  </li>
                ))}
            </ul>
          </Section>
          {last && (
            <p className="text-muted-foreground">
              Last session:{" "}
              <LinkButton onClick={() => open("history", last.id)}>
                {whenWords(last.start, session.now)}
              </LinkButton>
              , {lengthOf(last, session.now)}, {thousands(last.runes)} runes.{" "}
              {last.why}.
            </p>
          )}
        </div>
        <div className="space-y-5">
          <Section title="Today" className="[&_h2]:text-lg">
            <QuickChoices />
          </Section>
          <Section title="Also running" className="border-t border-border pt-3">
            <ul>
              {side.map((a) => (
                <li
                  key={a.id}
                  className="grid min-h-9 grid-cols-[7rem_minmax(0,1fr)_auto] items-center gap-x-3 max-[760px]:min-h-11"
                >
                  <LinkButton
                    className="text-foreground"
                    onClick={() => open("activities", a.id)}
                  >
                    {a.label}
                  </LinkButton>
                  <span
                    className={cn(
                      "truncate",
                      a.role === "needs"
                        ? "text-needs"
                        : "text-muted-foreground"
                    )}
                  >
                    {a.status}
                  </span>
                  <Switch
                    aria-label={a.label}
                    checked={on[a.key!]}
                    onCheckedChange={(v) => setSwitch(a.key!, v)}
                  />
                </li>
              ))}
            </ul>
          </Section>
        </div>
      </div>
    </div>
  )
}
