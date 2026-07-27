"use client"

import * as React from "react"
import Link from "next/link"
import { ChevronDown, Pencil, Plus, Search, X } from "lucide-react"

import { Empty, ErrorMessage, Field, Loading, NativeSelect, PageHeader } from "@/components/common"
import { StockBadge, StockPanel } from "@/components/stock/StockPanel"
import { FormDialog } from "@/components/FormDialog"
import { Button } from "@/components/ui/button"
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from "@/components/ui/dropdown-menu"
import { Input } from "@/components/ui/input"
import { api, unwrap, type CatalogGroup, type CatalogItem, type StockItem } from "@/lib/api/client"
import { bySection } from "@/lib/catalog-groups"
import { rupees } from "@/lib/format"
import { useAction, useCatalog, useCatalogGroups, useStock } from "@/lib/queries"
import { cn } from "@/lib/utils"

type Kind = "remedy" | "service"

function AddItem({ kind, groups, open, onOpenChange }: { kind: Kind; groups: CatalogGroup[]; open: boolean; onOpenChange: (o: boolean) => void }) {
    const [values, setValues] = React.useState({ name: "", size_ml: "5", unit_price: "", group_id: "" })
    const add = useAction(
        () =>
            unwrap(
                api.POST("/api/v1/catalog", {
                    body: {
                        kind,
                        name: values.name.trim(),
                        size_ml: kind === "remedy" && values.size_ml ? (Number(values.size_ml) as 5 | 15) : null,
                        unit_price: Number(values.unit_price),
                        group_id: kind === "remedy" && values.group_id ? values.group_id : null,
                    },
                }),
            ),
        "Added to catalog",
    )
    return (
        <FormDialog open={open} onOpenChange={onOpenChange} title={kind === "remedy" ? "New remedy" : "New service"}
            busy={add.isPending} onSubmit={() => add.mutateAsync(undefined)}>
            <Field label="Name">
                <Input required autoFocus value={values.name} onChange={(e) => setValues({ ...values, name: e.target.value })} />
            </Field>
            {kind === "remedy" && (
                <Field label="Sold as" hint="Add the same remedy again to offer both bottle sizes">
                    <NativeSelect value={values.size_ml} onChange={(e) => setValues({ ...values, size_ml: e.target.value })}>
                        <option value="5">5ml</option>
                        <option value="15">15ml</option>
                        <option value="">Per piece, like a Surya Pratima</option>
                    </NativeSelect>
                </Field>
            )}
            {kind === "remedy" && (
                <Field label="Group">
                    <NativeSelect value={values.group_id} onChange={(e) => setValues({ ...values, group_id: e.target.value })}>
                        <option value="">No group</option>
                        {groups.map((g) => <option key={g.id} value={g.id}>{g.name}</option>)}
                    </NativeSelect>
                </Field>
            )}
            <Field label="Price (Rs)">
                <Input type="number" inputMode="numeric" min={0} step={1} required value={values.unit_price}
                    onChange={(e) => setValues({ ...values, unit_price: e.target.value })} />
            </Field>
        </FormDialog>
    )
}

/** A group's name, and the name its items print as on quotes and bills (empty: each item's own name). */
function GroupDialog({ group, onOpenChange }: { group: CatalogGroup | null; onOpenChange: (o: boolean) => void }) {
    const [values, setValues] = React.useState({ name: group?.name ?? "", printed_name: group?.printed_name ?? "" })
    const body = { name: values.name.trim(), printed_name: values.printed_name.trim() || null }
    const save = useAction(
        () => group
            ? unwrap(api.PATCH("/api/v1/catalog/groups/{group_id}", { params: { path: { group_id: group.id } }, body }))
            : unwrap(api.POST("/api/v1/catalog/groups", { body })),
        group ? "Group saved" : "Group added",
    )
    return (
        <FormDialog open onOpenChange={onOpenChange} title={group ? `Edit ${group.name}` : "New group"}
            busy={save.isPending} onSubmit={() => save.mutateAsync(undefined)}>
            <Field label="Group name">
                <Input required autoFocus value={values.name} onChange={(e) => setValues({ ...values, name: e.target.value })} />
            </Field>
            <Field label="On quotes and bills, print as" hint="Leave empty to print each item's own name">
                <Input value={values.printed_name} placeholder="e.g. Devta Balancer" onChange={(e) => setValues({ ...values, printed_name: e.target.value })} />
            </Field>
            <p className="text-xs text-muted-foreground">
                With a name here, the client sees one line per size and price, like "{values.printed_name.trim() || "Devta Balancer"} (5ml) x 21".
                The app still keeps each item for stock, cost and installing. Bills already issued keep how they printed.
            </p>
        </FormDialog>
    )
}

function DeleteItem({ item, open, onOpenChange }: { item: CatalogItem; open: boolean; onOpenChange: (o: boolean) => void }) {
    const remove = useAction(
        () => unwrap(api.DELETE("/api/v1/catalog/{item_id}", { params: { path: { item_id: item.id } } })),
        `${item.name} deleted`,
    )
    return (
        <FormDialog open={open} onOpenChange={onOpenChange} destructive submitLabel="Delete" busy={remove.isPending}
            title={`Delete ${item.name}${item.size_ml ? ` ${item.size_ml}ml` : ""}?`}
            description="It has never been used on a charge, quote or stock count, so nothing else changes. Supplier products matched to it go back to the list to match. You can add it again any time."
            onSubmit={() => remove.mutateAsync(undefined)}>
            {null}
        </FormDialog>
    )
}

/** Tap a price to change it. New prices only apply to charges added from now on.
 *  Items never used can be deleted; used ones can only be hidden, since past records need them. */
function ItemRow({ item, stock, groups }: { item: CatalogItem; stock?: StockItem; groups: CatalogGroup[] }) {
    const [editing, setEditing] = React.useState(false)
    const [deleting, setDeleting] = React.useState(false)
    const [price, setPrice] = React.useState(String(item.unit_price))
    const [editingCode, setEditingCode] = React.useState(false)
    const [code, setCode] = React.useState(item.code ?? "")

    async function saveCode(event: React.FormEvent) {
        event.preventDefault()
        await update.mutateAsync({ code: code.trim() })
        setEditingCode(false)
    }
    const update = useAction(
        (body: { unit_price?: number; is_active?: boolean; group_id?: string | null; code?: string }) =>
            unwrap(api.PATCH("/api/v1/catalog/{item_id}", { params: { path: { item_id: item.id } }, body })),
    )

    async function savePrice(event: React.FormEvent) {
        event.preventDefault()
        await update.mutateAsync({ unit_price: Number(price) })
        setEditing(false)
    }

    return (
        <li className={cn("flex items-center gap-3 px-3 py-2", !item.is_active && "opacity-50")}>
            <div className="min-w-0 flex-1">
                <Link href={`/catalog/item?id=${item.id}`} className="block truncate text-sm font-medium underline-offset-2 hover:underline">
                    {item.name}
                </Link>
                {item.kind === "remedy" && (
                    <div className="mt-0.5 flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-muted-foreground">
                        <span>{item.size_ml ? `${item.size_ml}ml bottle` : "Per piece"}</span>
                        {stock && <StockBadge inStock={stock.in_stock} low={stock.low} counted={Boolean(stock.counted_on)} />}
                        {/* Codes matter where a group prints under one name: the report then names the item by its code. */}
                        {!(item.code || groups.find((g) => g.id === item.group_id)?.printed_name) ? null : editingCode ? (
                            <form onSubmit={saveCode} className="flex items-center gap-1">
                                <Input autoFocus maxLength={10} className="h-7 w-16 text-xs uppercase" placeholder="E1" value={code}
                                    onChange={(e) => setCode(e.target.value)} onBlur={() => setEditingCode(false)} />
                            </form>
                        ) : (
                            <button className="text-xs text-primary underline-offset-2 hover:underline" title="Zone code, used on the consultation report"
                                onClick={() => setEditingCode(true)}>{item.code ? `code ${item.code}` : "add code"}</button>
                        )}
                        <DropdownMenu>
                            <DropdownMenuTrigger className="text-xs text-primary underline-offset-2 hover:underline" aria-label={`Move ${item.name} to another group`}>
                                Move
                            </DropdownMenuTrigger>
                            <DropdownMenuContent align="start">
                                {groups.filter((g) => g.id !== item.group_id).map((g) => (
                                    <DropdownMenuItem key={g.id} onSelect={() => update.mutate({ group_id: g.id })}>{g.name}</DropdownMenuItem>
                                ))}
                                {item.group_id && <DropdownMenuItem onSelect={() => update.mutate({ group_id: null })}>No group</DropdownMenuItem>}
                            </DropdownMenuContent>
                        </DropdownMenu>
                        {stock?.latest_cost != null ? (
                            <span title="Latest purchase, after its discounts">
                                cost {rupees(stock.latest_cost)} · earns <span className="font-medium text-emerald-700 dark:text-emerald-300">{rupees(stock.margin ?? 0)}</span>
                            </span>
                        ) : (
                            <span>no purchase yet</span>
                        )}
                    </div>
                )}
            </div>
            {editing ? (
                <form onSubmit={savePrice} className="flex items-center gap-2">
                    <Input type="number" inputMode="numeric" min={0} step={1} autoFocus className="h-9 w-24" value={price} onChange={(e) => setPrice(e.target.value)} />
                    <Button size="sm" type="submit" disabled={update.isPending}>Save</Button>
                </form>
            ) : (
                <button className="rounded-md px-2 py-1 font-semibold tabular-nums hover:bg-secondary" onClick={() => setEditing(true)}>
                    {rupees(item.unit_price)}
                </button>
            )}
            {item.in_use ? (
                <Button size="sm" variant="ghost" className="text-xs" title="Used on past charges, quotes or stock counts, so it can only be hidden"
                    onClick={() => update.mutate({ is_active: !item.is_active })}>
                    {item.is_active ? "Hide" : "Show"}
                </Button>
            ) : (
                <Button size="sm" variant="ghost" className="text-xs text-rose-600 hover:text-rose-700 dark:text-rose-300" onClick={() => setDeleting(true)}>
                    Delete
                </Button>
            )}
            {deleting && <DeleteItem item={item} open={deleting} onOpenChange={setDeleting} />}
        </li>
    )
}

export default function CatalogPage() {
    const [kind, setKind] = React.useState<Kind>("remedy")
    const [showHidden, setShowHidden] = React.useState(false)
    const [adding, setAdding] = React.useState(false)
    const [editingGroup, setEditingGroup] = React.useState<CatalogGroup | "new" | null>(null)
    const [folded, setFolded] = React.useState<Set<string>>(new Set())
    const [query, setQuery] = React.useState("")
    const fold = (key: string) => setFolded((prev) => { const next = new Set(prev); if (next.has(key)) next.delete(key); else next.add(key); return next })
    const catalog = useCatalog(true)
    const groups = useCatalogGroups().data ?? []
    const stock = useStock()
    const stockById = new Map((stock.data?.items ?? []).map((s) => [s.catalog_item_id, s]))

    if (catalog.isPending) return <Loading />
    if (catalog.isError) return <ErrorMessage error={catalog.error} />
    // Matches the name, the Devta code (E1) or the group name; while searching every group is open.
    const terms = query.toLowerCase().split(/\s+/).filter(Boolean)
    const groupName = new Map(groups.map((g) => [g.id, g.name.toLowerCase()]))
    const matches = (i: CatalogItem) => {
        const text = `${i.name} ${i.code ?? ""} ${i.group_id ? groupName.get(i.group_id) ?? "" : ""}`.toLowerCase()
        return terms.every((t) => text.includes(t))
    }
    const items = catalog.data.filter((i) => i.kind === kind && (showHidden || i.is_active) && matches(i))
    const isFolded = (key: string) => terms.length === 0 && folded.has(key)
    const hiddenCount = catalog.data.filter((i) => i.kind === kind && !i.is_active).length

    return (
        <>
            <PageHeader
                title="Catalog"
                subtitle="Tap a price to change it. Old bills keep the price they were sold at."
                action={<Button onClick={() => setAdding(true)}><Plus className="mr-1 h-4 w-4" /> Add</Button>}
            />
            {stock.data && <StockPanel overview={stock.data} />}
            <div className="mb-4 grid grid-cols-2 gap-1 rounded-lg bg-secondary p-1">
                {(["remedy", "service"] as const).map((k) => (
                    <button key={k} onClick={() => setKind(k)}
                        className={cn("rounded-md py-2 text-sm font-medium", kind === k ? "bg-background shadow-sm" : "text-muted-foreground")}>
                        {k === "remedy" ? "Remedies" : "Services"}
                    </button>
                ))}
            </div>
            <div className="relative mb-4">
                <Search className="absolute left-3 top-3 h-4 w-4 text-muted-foreground" />
                <Input className="pl-9 pr-9" placeholder={kind === "remedy" ? "Search by name, code (E1) or group" : "Search services"}
                    value={query} onChange={(e) => setQuery(e.target.value)} />
                {query && (
                    <button className="absolute right-3 top-3 text-muted-foreground" aria-label="Clear search" onClick={() => setQuery("")}>
                        <X className="h-4 w-4" />
                    </button>
                )}
            </div>
            {items.length === 0 ? (
                <Empty>{terms.length ? `Nothing matches "${query.trim()}".` : "An empty shelf. Add the first item above."}</Empty>
            ) : (
                <div className="space-y-4">
                    {(kind === "remedy" ? bySection(items, groups) : [{ group: null, items }]).map((section) => (
                        <section key={section.group?.id ?? "none"}>
                            {kind === "remedy" && (
                                <div className="mb-1.5 flex items-center gap-2 px-1">
                                    <button className="flex items-center gap-1 text-xs font-semibold uppercase tracking-[0.14em] text-muted-foreground"
                                        aria-expanded={!isFolded(section.group?.id ?? "none")} onClick={() => fold(section.group?.id ?? "none")}>
                                        <ChevronDown className={cn("h-3.5 w-3.5 transition-transform", isFolded(section.group?.id ?? "none") && "-rotate-90")} />
                                        {section.group?.name ?? "No group"} · {section.items.length}
                                    </button>
                                    {section.group && (
                                        <>
                                            <span className="truncate text-xs text-muted-foreground">
                                                {section.group.printed_name ? `prints as "${section.group.printed_name}"` : "prints each name"}
                                            </span>
                                            <Button size="icon" variant="ghost" className="ml-auto h-7 w-7" aria-label={`Edit ${section.group.name}`}
                                                onClick={() => setEditingGroup(section.group)}><Pencil className="h-3.5 w-3.5" /></Button>
                                        </>
                                    )}
                                </div>
                            )}
                            {!isFolded(section.group?.id ?? "none") && (
                                <ul className="divide-y divide-amber-900/5 glass-card dark:divide-white/[0.06]">
                                    {section.items.map((item) => <ItemRow key={item.id} item={item} stock={stockById.get(item.id)} groups={groups} />)}
                                </ul>
                            )}
                        </section>
                    ))}
                </div>
            )}
            {kind === "remedy" && (
                <button className="mt-3 mr-4 text-xs text-primary underline-offset-2 hover:underline" onClick={() => setEditingGroup("new")}>
                    New group
                </button>
            )}
            {hiddenCount > 0 && (
                <button className="mt-3 text-xs text-muted-foreground underline" onClick={() => setShowHidden(!showHidden)}>
                    {showHidden ? "Hide" : "Show"} hidden items ({hiddenCount})
                </button>
            )}
            {adding && <AddItem kind={kind} groups={groups} open={adding} onOpenChange={setAdding} />}
            {editingGroup && <GroupDialog group={editingGroup === "new" ? null : editingGroup} onOpenChange={(o) => !o && setEditingGroup(null)} />}
        </>
    )
}
