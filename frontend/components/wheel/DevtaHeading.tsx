import type { DevtaPosition } from "@/lib/api/client"
import { cn } from "@/lib/utils"

/** A Devta's name with its zone code beside it. */
export function DevtaHeading({ position, large }: { position: DevtaPosition; large?: boolean }) {
    return (
        <div className="flex items-baseline gap-2">
            <span className={large ? "text-xl font-bold tracking-tight" : "font-semibold"}>{position.name}</span>
            {position.code && (
                <span className={cn("rounded-md bg-primary/10 px-1.5 py-0.5 font-semibold text-primary", large ? "text-sm" : "text-xs")}>
                    {position.code}
                </span>
            )}
        </div>
    )
}
