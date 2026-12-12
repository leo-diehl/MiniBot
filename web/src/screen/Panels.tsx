import { type ReactNode, useEffect, useState } from "react"
import {
  ArrowDown,
  ArrowLeft,
  ArrowRight,
  ArrowUp,
  Check,
  CircleAlert,
  MousePointer2,
} from "lucide-react"
import { cn } from "cn"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group"
import {
  type Area,
  type AreaInfo,
  type Rect,
  type Role,
  type Verdict,
  around,
  missingRoles,
} from "@/model/screen"
import { clock } from "@/model/words"
import { Choice } from "@/parts/Choice"
import { NumberField } from "@/parts/NumberField"
import { useRunning, useStore } from "@/state/store"

/** A close look at one part of the game window. */
export function CutOut({
  rect,
  children,
  className,
}: {
  rect: Rect
  children: ReactNode
  className?: string
}) {
  const r = around(rect, 2)
  return (
    <svg
      aria-hidden
      viewBox={`${r.x} ${r.y} ${r.w} ${r.h}`}
      className={cn("bg-field ring-1 ring-border", className)}
    >
      {children}
    </svg>
  )
}

export function AreaPanel({
  info,
  area,
  seen,
  users,
  drawing,
  scene,
  next,
  onDraw,
  onChange,
  onConfirm,
  onNext,
}: {
  info: AreaInfo
  area: Area | null
  seen: Verdict
  users: string[]
  drawing: boolean
  scene: ReactNode
  next: AreaInfo | undefined
  onDraw: (on: boolean) => void
  onChange: (area: Area | null) => void
  onConfirm: () => void
  onNext: () => void
}) {
  const running = useRunning()
  const [way, setWay] = useState<"move" | "resize">("move")
  const nudge = (dx: number, dy: number) =>
    area &&
    onChange(
      way === "move"
        ? { ...area, x: area.x + dx, y: area.y + dy, guess: false }
        : {
            ...area,
            w: Math.max(4, area.w + dx),
            h: Math.max(4, area.h + dy),
            guess: false,
          }
    )
  return (
    <div className="space-y-5">
      <header>
        <h2 className="text-lg font-semibold">{info.label}</h2>
        <p className="text-muted-foreground">
          {users.length
            ? `Used by ${users.join(", ")}`
            : "Not needed right now"}
        </p>
      </header>
      {drawing || !area ? (
        <div className="border-l-3 border-selection pl-3">
          <p>{info.how}</p>
          {drawing ? (
            <Button
              size="sm"
              variant="outline"
              className="mt-3"
              onClick={() => onDraw(false)}
            >
              Cancel
            </Button>
          ) : (
            <Button
              size="sm"
              variant="outline"
              className="mt-3"
              onClick={() => onDraw(true)}
            >
              {info.kind === "point" ? "Choose the place" : "Draw the frame"}
            </Button>
          )}
        </div>
      ) : (
        <>
          <div>
            <CutOut rect={area} className="h-24 w-full">
              {scene}
            </CutOut>
            <p
              aria-live="polite"
              className={cn(
                "mt-2 flex items-start gap-2 text-lg font-medium",
                !seen.ok && "text-needs"
              )}
            >
              {!seen.ok && (
                <CircleAlert className="mt-1 size-4 shrink-0" aria-hidden />
              )}
              {seen.text}
            </p>
            {seen.ok && info.kind === "number" && (
              <p className="text-muted-foreground">Does it match the game?</p>
            )}
          </div>
          {area.guess ? (
            <div className="border-l-3 border-selection pl-3">
              <p>
                {info.kind === "number" && !seen.ok
                  ? "It is not quite where it should be in the new window size. Move the frame over it, or draw it again."
                  : "This is where it should be in the new window size. Is it right?"}
              </p>
              <div className="mt-3 flex gap-2">
                {(info.kind !== "number" || seen.ok) && (
                  <Button
                    size="sm"
                    variant="outline"
                    className="border-selection text-selection"
                    onClick={onConfirm}
                  >
                    Yes, use it
                  </Button>
                )}
                <Button
                  size="sm"
                  variant="outline"
                  onClick={() => onDraw(true)}
                >
                  {info.kind === "point" ? "Choose it again" : "Draw it again"}
                </Button>
              </div>
            </div>
          ) : (
            <div className="flex flex-wrap gap-2">
              <Button size="sm" variant="outline" onClick={() => onDraw(true)}>
                {info.kind === "point" ? "Choose it again" : "Draw it again"}
              </Button>
              {next && (
                <Button
                  size="sm"
                  variant="outline"
                  className="border-selection text-selection"
                  onClick={onNext}
                >
                  Next: {next.label}
                </Button>
              )}
            </div>
          )}
          {running && (
            <p className="text-xs text-muted-foreground">
              A session is running. The bot uses this area from now on.
            </p>
          )}
          {info.kind === "picture" && (
            <Compare info={info} area={area} scene={scene} />
          )}
          {info.food && <Digits />}
          {info.kind === "number" && !info.food && (
            <p className="text-xs text-muted-foreground">
              Digits are built in for this screen.
            </p>
          )}
          {info.id === "bed" && (
            <TestRun
              name="Open the bed dialog, then close it"
              result="The dialog opened and was closed again."
            />
          )}
          <section>
            <h3 className="mb-2 font-semibold">Position</h3>
            <div className="grid grid-cols-[auto_1fr_auto_1fr] items-center gap-x-3 gap-y-2">
              {(
                [
                  ["x", "Left"],
                  ["w", "Width"],
                  ["y", "Top"],
                  ["h", "Height"],
                ] as const
              ).map(([key, label]) => (
                <label key={key} className="contents">
                  <span className="text-muted-foreground">{label}</span>
                  <NumberField
                    label={label}
                    min={key === "w" || key === "h" ? 4 : 0}
                    value={area[key]}
                    onSave={(v) =>
                      onChange({ ...area, [key]: v!, guess: false })
                    }
                    className="items-start"
                  />
                </label>
              ))}
            </div>
            <div className="mt-3 flex items-center gap-4">
              <div
                className="grid grid-cols-3 gap-1"
                role="group"
                aria-label={
                  way === "move" ? "Move by 1 point" : "Resize by 1 point"
                }
              >
                <span />
                <Nudge
                  label="Up"
                  onClick={() => nudge(0, -1)}
                  icon={<ArrowUp />}
                />
                <span />
                <Nudge
                  label="Left"
                  onClick={() => nudge(-1, 0)}
                  icon={<ArrowLeft />}
                />
                <Nudge
                  label="Down"
                  onClick={() => nudge(0, 1)}
                  icon={<ArrowDown />}
                />
                <Nudge
                  label="Right"
                  onClick={() => nudge(1, 0)}
                  icon={<ArrowRight />}
                />
              </div>
              <ToggleGroup
                size="sm"
                variant="outline"
                spacing={0}
                value={[way]}
                onValueChange={(v) => v.length && setWay(v[0] as typeof way)}
              >
                <ToggleGroupItem value="move">Move</ToggleGroupItem>
                <ToggleGroupItem value="resize">Resize</ToggleGroupItem>
              </ToggleGroup>
            </div>
            <p className="mt-2 text-xs text-muted-foreground max-[760px]:hidden">
              Or use the arrow keys on the picture. Shift: 10 points. Option:
              resize. Cmd Z: undo.
            </p>
          </section>
        </>
      )}
    </div>
  )
}

const Nudge = ({
  label,
  icon,
  onClick,
}: {
  label: string
  icon: ReactNode
  onClick: () => void
}) => (
  <Button
    size="icon-sm"
    variant="outline"
    aria-label={label}
    onClick={onClick}
    className="max-[760px]:size-11"
  >
    {icon}
  </Button>
)

function Compare({
  info,
  area,
  scene,
}: {
  info: AreaInfo
  area: Area
  scene: ReactNode
}) {
  const [saved, setSaved] = useState("12 Dec, 10:40")
  const now = useStore((s) => s.session.now)
  return (
    <section>
      <h3 className="mb-2 font-semibold">Compared with your picture</h3>
      <div className="flex gap-4 text-xs text-muted-foreground">
        <figure>
          <svg
            viewBox="0 0 36 36"
            className="size-20 bg-field ring-1 ring-border"
            aria-hidden
          >
            <rect
              x={2}
              y={2}
              width={32}
              height={32}
              fill="#1d2023"
              stroke="#4a5057"
            />
            {info.id === "boots" && (
              <path d="M12 8h8v14h10v8h-18z" fill="#5a5560" />
            )}
          </svg>
          <figcaption className="mt-1">Kept {saved}</figcaption>
        </figure>
        <figure>
          <CutOut rect={area} className="size-20">
            {scene}
          </CutOut>
          <figcaption className="mt-1">Now</figcaption>
        </figure>
      </div>
      <Button
        size="sm"
        variant="outline"
        className="mt-3"
        onClick={() => setSaved(`today, ${clock(now)}`)}
      >
        Keep a new picture
      </Button>
      <p className="mt-1.5 text-xs text-muted-foreground">
        {info.id === "ring"
          ? "Only while the slot is empty."
          : "Only while worn-out boots are in the slot."}
      </p>
    </section>
  )
}

/** Digits the bot has seen in this font. Only the small food numbers have to be taught on this screen. */
function Digits() {
  const { missingDigits, teach } = useStore()
  const [text, setText] = useState("")
  return (
    <section>
      <h3 className="mb-2 font-semibold">Digits</h3>
      <div className="flex gap-1" aria-hidden>
        {[..."0123456789"].map((d) => (
          <span
            key={d}
            className={cn(
              "flex h-8 w-7 items-center justify-center rounded-sm border font-mono",
              missingDigits.includes(d)
                ? "border-dashed border-waiting text-waiting"
                : "border-border"
            )}
          >
            {d}
          </span>
        ))}
      </div>
      <p className="mt-2 text-muted-foreground">
        {missingDigits.length
          ? `Still to teach: ${missingDigits.join(", ")}`
          : "All digits taught"}
      </p>
      {missingDigits.length > 0 && (
        <form
          className="mt-2 flex items-center gap-2"
          onSubmit={(e) => {
            e.preventDefault()
            teach([...text].filter((d) => /\d/.test(d)))
            setText("")
          }}
        >
          <label className="flex items-center gap-2">
            What does it say?
            <Input
              inputMode="numeric"
              value={text}
              onChange={(e) => setText(e.target.value.replace(/\D/g, ""))}
              className="h-7 w-16 border-control bg-field max-[760px]:h-9"
            />
          </label>
          <Button size="sm" variant="outline" type="submit" disabled={!text}>
            Teach
          </Button>
        </form>
      )}
    </section>
  )
}

const ROLES: { value: Role; label: string }[] = [
  { value: "work", label: "Work bag" },
  { value: "deposit", label: "Deposit" },
  { value: "supply", label: "Supply" },
  { value: "none", label: "Not used" },
]
export function ContainerPanel() {
  const { bags, setRole } = useStore()
  const missing = missingRoles(bags)
  return (
    <div className="space-y-5">
      <header>
        <h2 className="text-lg font-semibold">Containers</h2>
        <p className="text-pretty text-muted-foreground">
          Open the bags you use in the game. The bot knows them by the picture
          of their title.
        </p>
      </header>
      <ul className="border-y border-border">
        {bags.map((b) => (
          <li
            key={b.id}
            className="flex min-h-12 items-center justify-between gap-3 border-b border-border last:border-0"
          >
            <span>
              {b.title}
              <span className="block text-xs text-muted-foreground">
                {b.slots} slots
              </span>
            </span>
            <Choice
              label={`Role of ${b.title}`}
              className="w-32"
              value={b.role}
              options={ROLES}
              onChange={(v) => setRole(b.id, v as Role)}
            />
          </li>
        ))}
      </ul>
      {missing.length > 0 && (
        <p className="text-needs">Still needed: {missing.join(" and ")}.</p>
      )}
      <dl className="space-y-1.5 text-muted-foreground">
        <div>
          <dt className="inline text-foreground">Work bag:</dt>{" "}
          <dd className="inline">
            holds your blank and finished runes while you work.
          </dd>
        </div>
        <div>
          <dt className="inline text-foreground">Deposit:</dt>{" "}
          <dd className="inline">finished runes go here.</dd>
        </div>
        <div>
          <dt className="inline text-foreground">Supply:</dt>{" "}
          <dd className="inline">blank runes come from here.</dd>
        </div>
      </dl>
      <TestRun
        name="Move one stack"
        result="Moved one stack from the supply to the work bag."
        disabled={missing.length > 0}
      />
    </div>
  )
}

/** A test that clicks in the game: time to switch to Tibia first, and never during a session. */
function TestRun({
  name,
  result,
  disabled,
}: {
  name: string
  result: string
  disabled?: boolean
}) {
  const running = useRunning()
  const [count, setCount] = useState<number | null>(null)
  const [done, setDone] = useState<string | null>(null)
  useEffect(() => {
    if (count === null) return
    const timer = setTimeout(() => {
      if (count > 1) return setCount(count - 1)
      setCount(null)
      setDone(clock(useStore.getState().session.now))
    }, 1000)
    return () => clearTimeout(timer)
  }, [count])
  return (
    <section>
      <h3 className="mb-2 font-semibold">Test</h3>
      {count !== null ? (
        <p role="status" className="flex items-center gap-3">
          Switch to Tibia. The test starts in {count}.
          <Button size="sm" variant="outline" onClick={() => setCount(null)}>
            Cancel
          </Button>
        </p>
      ) : (
        <Button
          size="sm"
          variant="outline"
          disabled={running || disabled}
          onClick={() => setCount(5)}
        >
          <MousePointer2 /> {name}
        </Button>
      )}
      <p className="mt-1.5 text-xs text-muted-foreground">
        {running
          ? "Stop the session first. This test uses your mouse."
          : "Uses your mouse in Tibia for about 3 s."}
      </p>
      {done && count === null && (
        <p className="mt-2 flex items-center gap-2">
          <Check className="size-4 text-working" aria-hidden /> {result}{" "}
          <span className="text-muted-foreground">{done}</span>
        </p>
      )}
    </section>
  )
}
