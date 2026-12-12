import { cn } from "cn"
import {
  Select,
  SelectContent,
  SelectGroup,
  SelectItem,
  SelectLabel,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"

export interface Option {
  value: string
  label: string
  group?: string
}

/** A select that shows labels, not ids. */
export function Choice({
  value,
  options,
  onChange,
  label,
  placeholder = "Choose…",
  className,
  autoFocus,
  invalid,
}: {
  value: string | null
  options: Option[]
  onChange: (value: string) => void
  label: string
  placeholder?: string
  className?: string
  autoFocus?: boolean
  invalid?: boolean
}) {
  const groups = [...new Set(options.map((o) => o.group))]
  return (
    <Select
      items={options}
      value={value}
      onValueChange={(v) => v !== null && onChange(v as string)}
    >
      <SelectTrigger
        size="sm"
        aria-label={label}
        aria-invalid={invalid || undefined}
        autoFocus={autoFocus}
        className={cn(
          "min-w-0 border-control bg-field max-[760px]:h-9!",
          className
        )}
      >
        <SelectValue placeholder={placeholder} />
      </SelectTrigger>
      <SelectContent
        alignItemWithTrigger={false}
        align="start"
        className="w-auto min-w-(--anchor-width)"
      >
        {groups.map((g) => (
          <SelectGroup key={g ?? "all"}>
            {g && <SelectLabel>{g}</SelectLabel>}
            {options
              .filter((o) => o.group === g)
              .map((o) => (
                <SelectItem key={o.value} value={o.value}>
                  {o.label}
                </SelectItem>
              ))}
          </SelectGroup>
        ))}
      </SelectContent>
    </Select>
  )
}
