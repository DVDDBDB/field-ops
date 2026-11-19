import { ChevronDown } from "lucide-react";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { Checkbox } from "@/components/ui/checkbox";

export function MultiSelect({ id, value = [], onChange, options, placeholder = "None", testId }) {
  const label = options.filter(([v]) => value.includes(v)).map(([, l]) => l).join(", ");
  const toggle = (v) => onChange(value.includes(v) ? value.filter((x) => x !== v) : [...value, v]);
  return (
    <Popover>
      <PopoverTrigger id={id} data-testid={testId} className="fp-input flex items-center justify-between text-left">
        <span className={label ? "truncate" : "truncate text-muted-foreground"}>{label || placeholder}</span>
        <ChevronDown className="h-4 w-4 shrink-0 text-muted-foreground" />
      </PopoverTrigger>
      <PopoverContent align="start" className="max-h-64 w-[--radix-popover-trigger-width] overflow-y-auto p-1">
        {options.length === 0 ? <p className="px-2 py-1.5 text-sm text-muted-foreground">No options</p> : null}
        {options.map(([v, l]) => (
          <label key={v} className="flex cursor-pointer items-center gap-2 rounded-md px-2 py-1.5 text-sm hover:bg-muted">
            <Checkbox checked={value.includes(v)} onCheckedChange={() => toggle(v)} data-testid={`${testId}-option-${v}`} />
            {l}
          </label>
        ))}
      </PopoverContent>
    </Popover>
  );
}
