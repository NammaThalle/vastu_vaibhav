import type { DevtaPosition } from "@/lib/api/client"

/** Positions matching every word typed, by Devta name, zone code or direction; null when nothing is typed. */
export function findPositions(positions: DevtaPosition[], query: string): DevtaPosition[] | null {
    const terms = query.toLowerCase().split(/\s+/).filter(Boolean)
    if (terms.length === 0) return null
    return positions.filter((p) => {
        const text = `${p.name} ${p.code ?? ""} ${p.key} ${p.direction}`.toLowerCase()
        return terms.every((t) => text.includes(t))
    })
}
