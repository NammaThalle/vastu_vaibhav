import type { CatalogGroup } from "@/lib/api/client"

export type Section<T> = { group: CatalogGroup | null; items: T[] }

/** Items split by catalog group, in the groups' order; items without a group come last. */
export function bySection<T extends { group_id?: string | null }>(items: T[], groups: CatalogGroup[]): Section<T>[] {
    const order = new Map(groups.map((group, index) => [group.id, index]))
    const sections = new Map<string, Section<T>>()
    for (const item of items) {
        const key = item.group_id && order.has(item.group_id) ? item.group_id : ""
        const section = sections.get(key) ?? { group: groups.find((g) => g.id === key) ?? null, items: [] }
        section.items.push(item)
        sections.set(key, section)
    }
    const rank = (section: Section<T>) => (section.group ? order.get(section.group.id)! : groups.length)
    for (const section of sections.values()) section.items.sort(byZoneCode)
    return [...sections.values()].sort((a, b) => rank(a) - rank(b))
}

const ZONES = "NESW"

/** Devta zone codes first in the order N1..N8, E1..E8, S1..S8, W1..W8; everything else keeps its order after them. */
function byZoneCode<T>(a: T, b: T): number {
    const position = (item: T) => {
        const found = /^([NESW])(\d+)$/.exec((item as { code?: string | null }).code ?? "")
        return found ? ZONES.indexOf(found[1]) * 100 + Number(found[2]) : Infinity
    }
    const [x, y] = [position(a), position(b)]
    return x === y ? 0 : x < y ? -1 : 1
}
