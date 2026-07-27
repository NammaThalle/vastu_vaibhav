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
    return [...sections.values()].sort((a, b) => rank(a) - rank(b))
}
