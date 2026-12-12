import type { ReactNode } from "react"
import { cn } from "cn"
import {
  CircleDashed,
  CircleDot,
  DoorOpen,
  EyeOff,
  Pause,
  Square,
  Timer,
  TriangleAlert,
} from "lucide-react"
import type { Look, Role } from "@/model/session"
import { thousands } from "@/model/words"
import {
  Tooltip,
  TooltipContent,
  TooltipTrigger,
} from "@/components/ui/tooltip"

export const ROLE_TEXT: Record<Role, string> = {
  working: "text-working",
  waiting: "text-waiting",
  needs: "text-needs",
  off: "text-off",
}
const ICONS: Record<Look, typeof CircleDot> = {
  idle: CircleDashed,
  countdown: Timer,
  working: CircleDot,
  waiting: Pause,
  away: DoorOpen,
  needs: TriangleAlert,
  ended: Square,
}
export function StateIcon({
  look,
  className,
}: {
  look: Look
  className?: string
}) {
  const Icon = ICONS[look]
  return (
    <Icon
      aria-hidden
      className={cn("size-4 shrink-0", className)}
      strokeWidth={look === "working" ? 2.25 : 1.75}
    />
  )
}

/** A bar that fills towards something. `mark` is where it has to get to when it can go past it. */
export function Bar({
  value,
  max,
  mark,
  role = "working",
  className,
}: {
  value: number
  max: number
  mark?: number
  role?: Role
  className?: string
}) {
  const part = Math.min(100, Math.max(0, (value / max) * 100))
  return (
    <span
      className={cn(
        "relative block h-1.5 w-full rounded-full bg-field ring-1 ring-border",
        className
      )}
      aria-hidden
    >
      <span
        className={cn(
          "block h-full rounded-full transition-[width] duration-300",
          role === "working"
            ? "bg-working"
            : role === "waiting"
              ? "bg-waiting"
              : "bg-off"
        )}
        style={{ width: `${part}%` }}
      />
      {mark !== undefined && mark < max && (
        <span
          className="absolute -inset-y-1 w-0.5 bg-foreground"
          style={{ left: `${(mark / max) * 100}%` }}
        />
      )}
    </span>
  )
}

/** One number the bot reads, with every way it can be missing. */
export function Reading({
  label,
  value,
  read,
  lastSeen,
  note,
}: {
  label: string
  value: number
  read: "ok" | "unreadable" | "not_now"
  lastSeen?: string
  note?: string
}) {
  return (
    <div className="min-w-0">
      <div className="text-xs text-muted-foreground">{label}</div>
      {read === "ok" && (
        <div className="text-[22px] leading-[26px] font-medium">
          {thousands(value)}
        </div>
      )}
      {read === "unreadable" && (
        <div className="hatched mt-0.5 rounded-sm px-2 py-1 text-waiting">
          <span className="flex items-center gap-1.5 font-medium">
            <EyeOff className="size-4" aria-hidden /> Can't read
          </span>
          {lastSeen && (
            <span className="text-xs text-muted-foreground">{lastSeen}</span>
          )}
        </div>
      )}
      {read === "not_now" && (
        <Tip text={note ?? "This phase doesn't need this number."}>
          <div className="w-fit leading-[26px] text-faint" tabIndex={0}>
            not read now
          </div>
        </Tip>
      )}
    </div>
  )
}

export function Tip({
  text,
  children,
}: {
  text: ReactNode
  children: ReactNode
}) {
  return (
    <Tooltip>
      <TooltipTrigger render={<span className="contents" />}>
        {children}
      </TooltipTrigger>
      <TooltipContent className="max-w-72">{text}</TooltipContent>
    </Tooltip>
  )
}

export function Section({
  title,
  aside,
  children,
  className,
}: {
  title: string
  aside?: ReactNode
  children: ReactNode
  className?: string
}) {
  return (
    <section className={cn("min-w-0", className)}>
      <div className="mb-2 flex min-h-6 items-baseline justify-between gap-3">
        <h2 className="font-semibold">{title}</h2>
        {aside}
      </div>
      {children}
    </section>
  )
}

export const Tag = ({
  children,
  role = "off",
  className,
}: {
  children: ReactNode
  role?: Role | "selection"
  className?: string
}) => (
  <span
    className={cn(
      "inline-flex shrink-0 items-center gap-1 rounded-sm border px-1.5 text-[11px] leading-[18px] font-medium whitespace-nowrap",
      role === "selection"
        ? "border-selection/50 text-selection"
        : role === "off"
          ? "border-border text-muted-foreground"
          : cn(ROLE_TEXT[role], "border-current/40"),
      className
    )}
  >
    {children}
  </span>
)

export const LinkButton = ({
  className,
  ...props
}: React.ComponentProps<"button">) => (
  <button
    type="button"
    className={cn(
      "rounded-xs text-left text-selection underline-offset-4 hover:underline",
      className
    )}
    {...props}
  />
)

/** A setting: its name and help on the left, its control on the right. */
export const Field = ({
  label,
  help,
  children,
}: {
  label: ReactNode
  help?: ReactNode
  children: ReactNode
}) => (
  <div className="flex min-h-9 items-center justify-between gap-4 py-1 max-[760px]:min-h-11">
    <span className="min-w-0">
      {label}
      {help && (
        <span className="block text-xs text-pretty text-muted-foreground">
          {help}
        </span>
      )}
    </span>
    <span className="flex shrink-0 justify-end">{children}</span>
  </div>
)
