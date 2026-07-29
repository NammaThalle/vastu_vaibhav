"use client"

import { CalendarRange, Check, ChevronDown } from "lucide-react"

import { Button } from "@/components/ui/button"
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from "@/components/ui/dropdown-menu"
import { shortDate } from "@/lib/format"
import type { Period } from "@/lib/periods"

/** The period a report covers: a financial year, a month, or any two dates. */
export function PeriodPicker({ choices, choice, label, from, to, onChoice }: {
    choices: Period[]; choice: string; label: string; from: string; to: string; onChoice: (id: string) => void
}) {
    return (
        <DropdownMenu>
            <DropdownMenuTrigger asChild>
                <Button variant="outline" className="h-auto shrink-0 gap-2 py-1.5">
                    <span className="flex items-center gap-1.5 text-sm font-semibold"><CalendarRange className="h-4 w-4" /> {label}</span>
                    <span className="hidden text-xs font-normal text-muted-foreground sm:inline">{shortDate(from)} to {shortDate(to)}</span>
                    <ChevronDown className="h-3.5 w-3.5" />
                </Button>
            </DropdownMenuTrigger>
            <DropdownMenuContent align="end" className="w-56">
                {[...choices, { id: "custom", label: "Choose dates..." }].map((c) => (
                    <DropdownMenuItem key={c.id} onSelect={() => onChoice(c.id)} className="justify-between">
                        {c.label}
                        {choice === c.id && <Check className="h-4 w-4 text-primary" />}
                    </DropdownMenuItem>
                ))}
            </DropdownMenuContent>
        </DropdownMenu>
    )
}
