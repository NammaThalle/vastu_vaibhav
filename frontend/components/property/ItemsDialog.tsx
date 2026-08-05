"use client"

import * as React from "react"
import { Compass, List, Search, X } from "lucide-react"

import { Field } from "@/components/common"
import { FormDialog } from "@/components/FormDialog"
import { Chips, DISCOUNTS } from "@/components/property/dialogs"
import { Stepper } from "@/components/property/Stepper"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { WheelPicker } from "@/components/wheel/WheelPicker"
import { api, unwrap, type CatalogItem, type Quote, type Schemas } from "@/lib/api/client"
import { rupees, todayIso } from "@/lib/format"
import { bySection } from "@/lib/catalog-groups"
import { useAction, useCatalog, useCatalogGroups, useDevtas } from "@/lib/queries"
import { cn } from "@/lib/utils"

type Tab = "remedy" | "service" | "other"

/** Catalog items grouped by name, so a remedy shows once with its 5ml/15ml choices.
 *  A remedy without a size is sold per piece. */
type Group = { name: string; bySize: Map<number | null, CatalogItem>; group_id: string | null; code: string | null }

function groupItems(items: CatalogItem[], kind: "remedy" | "service"): Group[] {
    const groups = new Map<string, Group>()
    for (const item of items.filter((i) => i.kind === kind)) {
        const group = groups.get(item.name) ?? { name: item.name, bySize: new Map(), group_id: item.group_id ?? null, code: item.code ?? null }
        group.bySize.set(item.size_ml, item)
        groups.set(item.name, group)
    }
    return [...groups.values()].sort((a, b) => a.name.localeCompare(b.name))
}

const sizeLabel = (size: number | null) => (size ? `${size}ml` : "per piece")

function GroupRow({
    group,
    quantities,
    setQuantity,
    notes,
    setNote,
}: {
    group: Group
    quantities: Map<string, number>
    setQuantity: (itemId: string, qty: number) => void
    notes: Map<string, string>
    setNote: (itemId: string, note: string) => void
}) {
    const sizes = [...group.bySize.keys()].sort((a, b) => (a ?? 0) - (b ?? 0))
    const [size, setSize] = React.useState<number | null>(sizes.includes(5) ? 5 : sizes[0])
    const item = group.bySize.get(size)!
    const chosen = sizes.reduce<number>((sum, s) => sum + (quantities.get(group.bySize.get(s)!.id) ?? 0), 0)

    return (
        <li className={cn("px-1 py-2", chosen > 0 && "bg-primary/5")}>
            <div className="flex items-center gap-3">
                <div className="min-w-0 flex-1">
                    <div className="truncate text-sm font-medium">{group.name}</div>
                    <div className="mt-1 flex items-center gap-2 text-xs text-muted-foreground">
                        {rupees(item.unit_price)}
                        {sizes.length > 1 &&
                            sizes.map((s) => (
                                <button
                                    key={s}
                                    type="button"
                                    onClick={() => setSize(s)}
                                    className={cn("rounded border px-1.5 py-0.5", s === size ? "border-primary text-primary" : "border-border")}
                                >
                                    {sizeLabel(s)}{(quantities.get(group.bySize.get(s)!.id) ?? 0) > 0 ? ` (${quantities.get(group.bySize.get(s)!.id)})` : ""}
                                </button>
                            ))}
                        {sizes.length === 1 && <span>{sizeLabel(item.size_ml)}</span>}
                    </div>
                </div>
                <Stepper value={quantities.get(item.id) ?? 0} onChange={(n) => setQuantity(item.id, n)} />
            </div>
            {(quantities.get(item.id) ?? 0) > 0 && (
                <Input
                    className="mt-2 h-9 text-sm"
                    aria-label={`Where the ${group.name} goes`}
                    placeholder="Where? Shutter, main door, main gate"
                    value={notes.get(item.id) ?? ""}
                    onChange={(e) => setNote(item.id, e.target.value)}
                />
            )}
        </li>
    )
}

type ChargeLine = Schemas["ChargeLine"]

/** What an open quote holds, in the shapes the dialog edits: pieces and where they go per catalog item,
 *  the price each was quoted at, one typed line, one discount, and any further typed lines as they are. */
function fromQuote(quote: Quote) {
    const quantities = new Map<string, number>()
    const notes = new Map<string, string>()
    const prices = new Map<string, number>()
    const typed: ChargeLine[] = []
    let discount = { description: "", amount: "" }
    const extras: ChargeLine[] = []
    for (const line of quote.lines) {
        if (line.catalog_item_id && line.kind === "charge") {
            const id = line.catalog_item_id
            quantities.set(id, (quantities.get(id) ?? 0) + line.quantity)
            if (line.note) notes.set(id, [notes.get(id), line.note].filter(Boolean).join("; "))
            if (!prices.has(id)) prices.set(id, line.unit_price)
        } else if (line.kind === "discount" && !discount.description) {
            discount = { description: line.description, amount: String(line.unit_price) }
        } else {
            typed.push({ kind: line.kind, description: line.description, note: line.note, quantity: line.quantity, unit_price: line.unit_price })
        }
    }
    const [first, ...rest] = typed
    const other = first && first.kind === "charge"
        ? { description: first.description ?? "", unit_price: String(first.unit_price ?? ""), quantity: String(first.quantity ?? 1) }
        : { description: "", unit_price: "", quantity: "1" }
    extras.push(...(first && first.kind !== "charge" ? typed : rest))
    return { quantities, notes, prices, other, discount, extras }
}

/**
 * Add everything sold or done on one day in one go: remedies, services and one free-text line.
 * In quote mode the same lines become a numbered quote instead of charges; given a quote, they
 * replace what it holds.
 */
export function ItemsDialog({
    propertyId,
    open,
    onOpenChange,
    mode = "charges",
    editing,
}: {
    propertyId: string
    open: boolean
    onOpenChange: (o: boolean) => void
    mode?: "charges" | "quote"
    editing?: Quote
}) {
    const start = React.useMemo(() => (editing ? fromQuote(editing) : null), [editing])
    const catalog = useCatalog()
    const catalogGroups = useCatalogGroups().data ?? []
    const devtas = useDevtas()
    const [tab, setTab] = React.useState<Tab>("remedy")
    const [view, setView] = React.useState<"list" | "wheel">("list")
    const [query, setQuery] = React.useState("")
    const [date, setDate] = React.useState(editing?.issued_on ?? todayIso())
    const [quantities, setQuantities] = React.useState<Map<string, number>>(start?.quantities ?? new Map())
    const [notes, setNotes] = React.useState<Map<string, string>>(start?.notes ?? new Map())
    const [other, setOther] = React.useState(start?.other ?? { description: "", unit_price: "", quantity: "1" })
    const [quoteNotes, setQuoteNotes] = React.useState(editing?.notes ?? "")
    const [discount, setDiscount] = React.useState(start?.discount ?? { description: "", amount: "" })
    const [extras, setExtras] = React.useState<ChargeLine[]>(start?.extras ?? [])
    const prices = start?.prices ?? new Map<string, number>()   // what each piece was quoted at, kept when editing
    const quoting = mode === "quote" || !!editing

    const items = catalog.data ?? []
    const byId = new Map(items.map((i) => [i.id, i]))
    const setQuantity = (id: string, qty: number) =>
        setQuantities((prev) => new Map(prev).set(id, Math.max(0, qty)))
    const setNote = (id: string, note: string) => setNotes((prev) => new Map(prev).set(id, note))

    const lines: ChargeLine[] = [...quantities.entries()]
        .filter(([, qty]) => qty > 0)
        .map(([catalog_item_id, quantity]) => ({
            catalog_item_id, quantity, note: notes.get(catalog_item_id)?.trim() || null, unit_price: prices.get(catalog_item_id),
        }))
    if (other.description.trim() && Number(other.unit_price) >= 0 && other.unit_price !== "") {
        lines.push({ description: other.description.trim(), unit_price: Number(other.unit_price), quantity: Math.max(1, Number(other.quantity) || 1) })
    }
    lines.push(...extras)
    const subtotal = lines.filter((l) => l.kind !== "discount").reduce(
        (sum, l) => sum + (l.unit_price ?? byId.get(l.catalog_item_id!)?.unit_price ?? 0) * (l.quantity ?? 1),
        0,
    )
    const count = lines.filter((l) => l.kind !== "discount").reduce((sum, l) => sum + (l.quantity ?? 1), 0)

    // A quote says what the client will pay, so it can carry a discount (a BNI 10%, say).
    // Charges get theirs from the separate discount button.
    const discountAmount = quoting && discount.description.trim() ? Number(discount.amount) || 0 : 0
    if (discountAmount > 0) lines.push({ kind: "discount", description: discount.description.trim(), unit_price: discountAmount, quantity: 1 })
    const total = subtotal - discountAmount - extras.filter((l) => l.kind === "discount").reduce((sum, l) => sum + (l.unit_price ?? 0) * (l.quantity ?? 1), 0)

    const save = useAction(
        (): Promise<unknown> =>
            editing
                ? unwrap(api.PUT("/api/v1/quotes/{quote_id}", {
                    params: { path: { quote_id: editing.id } },
                    body: { issued_on: date, notes: quoteNotes.trim() || null, lines },
                }))
                : quoting
                ? unwrap(api.POST("/api/v1/properties/{property_id}/quotes", {
                    params: { path: { property_id: propertyId } },
                    body: { issued_on: date, notes: quoteNotes.trim() || null, lines },
                }))
                : unwrap(api.POST("/api/v1/properties/{property_id}/charges", {
                    params: { path: { property_id: propertyId } },
                    body: { charge_date: date, lines },
                })),
        editing ? "Quote changed" : quoting ? "Quote made" : `${count} item${count === 1 ? "" : "s"} added`,
    )

    const groups = tab === "other" ? [] : groupItems(items, tab)
    const shown = query ? groups.filter((g) => g.name.toLowerCase().includes(query.toLowerCase())) : groups

    return (
        <FormDialog
            open={open}
            onOpenChange={onOpenChange}
            title={editing ? `Edit quote ${editing.quote_no}` : quoting ? "New quote" : "Add remedies and services"}
            submitLabel={count ? `${editing ? "Save" : quoting ? "Quote" : "Add"} ${count} for ${rupees(total)}` : editing ? "Save quote" : quoting ? "Make quote" : "Add"}
            busy={save.isPending}
            disabled={lines.length === 0}
            onSubmit={() => save.mutateAsync(undefined)}
        >
            <Field label="Date">
                <Input type="date" required value={date} onChange={(e) => setDate(e.target.value)} />
            </Field>

            <div className="grid grid-cols-3 gap-1 rounded-lg bg-secondary p-1">
                {(["remedy", "service", "other"] as const).map((t) => (
                    <button
                        key={t}
                        type="button"
                        onClick={() => setTab(t)}
                        className={cn("rounded-md py-2 text-sm font-medium", tab === t ? "bg-background shadow-sm" : "text-muted-foreground")}
                    >
                        {t === "remedy" ? "Remedies" : t === "service" ? "Services" : "Other"}
                    </button>
                ))}
            </div>

            {tab === "other" ? (
                <div className="space-y-4">
                    <Field label="Description">
                        <Input value={other.description} onChange={(e) => setOther({ ...other, description: e.target.value })} />
                    </Field>
                    <div className="grid grid-cols-2 gap-3">
                        <Field label="Price (Rs)">
                            <Input type="number" inputMode="numeric" min={0} step={1} value={other.unit_price} onChange={(e) => setOther({ ...other, unit_price: e.target.value })} />
                        </Field>
                        <Field label="Quantity">
                            <Input type="number" inputMode="numeric" min={1} step={1} value={other.quantity} onChange={(e) => setOther({ ...other, quantity: e.target.value })} />
                        </Field>
                    </div>
                    {extras.length > 0 && (
                        <ul className="divide-y rounded-2xl border border-amber-900/10 text-sm dark:border-white/10">
                            {extras.map((line, index) => (
                                <li key={index} className="flex items-center gap-2 px-3 py-2">
                                    <span className="min-w-0 flex-1 truncate">{line.kind === "discount" ? "Discount: " : ""}{line.description}</span>
                                    <span className="tabular-nums">{rupees((line.unit_price ?? 0) * (line.quantity ?? 1))}</span>
                                    <Button type="button" size="icon" variant="ghost" className="h-7 w-7" aria-label={`Remove ${line.description}`}
                                        onClick={() => setExtras(extras.filter((_, i) => i !== index))}><X className="h-4 w-4" /></Button>
                                </li>
                            ))}
                        </ul>
                    )}
                </div>
            ) : (
                <>
                    <div className="flex items-center gap-2">
                        <div className="relative min-w-0 flex-1">
                            <Search className="absolute left-3 top-3 h-4 w-4 text-muted-foreground" />
                            <Input className="pl-9" placeholder="Search" value={query} onChange={(e) => setQuery(e.target.value)} />
                        </div>
                        {tab === "remedy" && (
                            <div className="grid shrink-0 grid-cols-2 gap-1 rounded-lg bg-secondary p-1" role="group" aria-label="How to choose remedies">
                                {([["list", "List", List], ["wheel", "Wheel", Compass]] as const).map(([key, label, Icon]) => (
                                    <button key={key} type="button" aria-pressed={view === key} onClick={() => setView(key)}
                                        className={cn("flex items-center gap-1 rounded-md px-2 py-1.5 text-sm font-medium", view === key ? "bg-background shadow-sm" : "text-muted-foreground")}>
                                        <Icon className="h-4 w-4" />{label}
                                    </button>
                                ))}
                            </div>
                        )}
                    </div>
                    {tab === "remedy" && view === "wheel" ? (
                        <div className="max-h-[52dvh] overflow-y-auto rounded-2xl border border-white/70 bg-white/50 dark:border-white/[0.08] dark:bg-white/[0.03]">
                            {devtas.isPending && <p className="p-4 text-center text-sm text-muted-foreground">Loading the wheel...</p>}
                            {devtas.isError && <p className="p-4 text-center text-sm text-destructive">The wheel could not be loaded. Use the list instead.</p>}
                            {devtas.data && (
                                <WheelPicker positions={devtas.data} query={query} quantities={quantities} setQuantity={setQuantity} notes={notes} setNote={setNote} />
                            )}
                        </div>
                    ) : (
                    <ul className="h-[42dvh] divide-y divide-amber-900/5 overflow-y-auto rounded-2xl border border-white/70 bg-white/50 dark:divide-white/[0.06] dark:border-white/[0.08] dark:bg-white/[0.03]">
                        {bySection(shown, tab === "remedy" ? catalogGroups : []).map((section) => (
                            <React.Fragment key={section.group?.id ?? "none"}>
                                {tab === "remedy" && catalogGroups.length > 0 && (
                                    <li className="sticky top-0 z-10 bg-secondary/90 px-3 py-1 text-xs font-semibold uppercase tracking-[0.12em] text-muted-foreground backdrop-blur">
                                        {section.group?.name ?? "No group"}
                                    </li>
                                )}
                                {section.items.map((group) => (
                                    <GroupRow key={group.name} group={group} quantities={quantities} setQuantity={setQuantity} notes={notes} setNote={setNote} />
                                ))}
                            </React.Fragment>
                        ))}
                        {shown.length === 0 && <li className="p-4 text-center text-sm text-muted-foreground">Nothing found. Use Other, or add it in Catalog.</li>}
                    </ul>
                    )}
                </>
            )}
            {quoting && (
                <div className="space-y-2 rounded-2xl border border-amber-900/10 p-3 dark:border-white/10">
                    <div className="text-sm font-medium">Discount (optional)</div>
                    <Chips options={DISCOUNTS} value={discount.description} onPick={(description) => setDiscount({ ...discount, description })} />
                    <div className="grid grid-cols-2 gap-2">
                        <Input aria-label="Discount reason" placeholder="Reason" value={discount.description}
                            onChange={(e) => setDiscount({ ...discount, description: e.target.value })} />
                        <Input aria-label="Discount amount" type="number" inputMode="numeric" min={0} step={1} placeholder="Amount (Rs)"
                            value={discount.amount} onChange={(e) => setDiscount({ ...discount, amount: e.target.value })} />
                    </div>
                    {subtotal > 0 && (
                        <button type="button" className="text-xs text-primary underline-offset-2 hover:underline"
                            onClick={() => setDiscount({ description: discount.description || DISCOUNTS[0], amount: String(Math.round(subtotal / 10)) })}>
                            10% of {rupees(subtotal)} is {rupees(Math.round(subtotal / 10))}
                        </button>
                    )}
                </div>
            )}
            {quoting && (
                <Field label="Notes on the quote (optional)">
                    <Input value={quoteNotes} onChange={(e) => setQuoteNotes(e.target.value)} placeholder="e.g. Valid for 30 days" />
                </Field>
            )}
        </FormDialog>
    )
}
