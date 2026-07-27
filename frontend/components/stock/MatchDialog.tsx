"use client"

import * as React from "react"
import { Plus, X } from "lucide-react"

import { Field, NativeSelect } from "@/components/common"
import { FormDialog } from "@/components/FormDialog"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { api, unwrap, type CatalogItem, type SupplierProduct } from "@/lib/api/client"
import { rupees } from "@/lib/format"
import { useAction, useCatalog } from "@/lib/queries"
import { cn } from "@/lib/utils"

type Choice = "existing" | "set" | "new" | "personal"
type Part = { catalog_item_id: string; quantity: string }

/** Remedies of the product's size first, then the rest. */
function RemedySelect({ remedies, size, value, onChange }: {
    remedies: CatalogItem[]; size: number | null; value: string; onChange: (id: string) => void
}) {
    return (
        <NativeSelect required aria-label="Catalog remedy" value={value} onChange={(e) => onChange(e.target.value)}>
            <option value="">Choose...</option>
            <optgroup label={size ? `${size}ml` : "Same size"}>
                {remedies.filter((i) => i.size_ml === size).map((i) => <option key={i.id} value={i.id}>{i.name}{i.size_ml ? ` (${i.size_ml}ml)` : ""}</option>)}
            </optgroup>
            <optgroup label="Other sizes">
                {remedies.filter((i) => i.size_ml !== size).map((i) => <option key={i.id} value={i.id}>{i.name}{i.size_ml ? ` (${i.size_ml}ml)` : " (per piece)"}</option>)}
            </optgroup>
        </NativeSelect>
    )
}

/** Say once what a supplier product is; every order with it follows. */
export function MatchDialog({ product, onOpenChange }: { product: SupplierProduct; onOpenChange: (o: boolean) => void }) {
    const catalog = useCatalog()
    const remedies = (catalog.data ?? []).filter((i) => i.kind === "remedy")
    const isSet = product.parts.length > 1 || (product.parts[0]?.quantity ?? 1) > 1
    const suggested = product.suggested_catalog_item_id ?? (isSet ? "" : product.parts[0]?.catalog_item_id) ?? ""
    const [choice, setChoice] = React.useState<Choice>(
        product.not_for_business ? "personal" : isSet ? "set" : suggested || !product.matched ? "existing" : "new")
    const [itemId, setItemId] = React.useState(suggested)
    const [parts, setParts] = React.useState<Part[]>(isSet
        ? product.parts.map((p) => ({ catalog_item_id: p.catalog_item_id, quantity: String(p.quantity ?? 1) }))
        : [{ catalog_item_id: "", quantity: "1" }, { catalog_item_id: "", quantity: "1" }])
    const setPart = (index: number, change: Partial<Part>) => setParts(parts.map((p, i) => (i === index ? { ...p, ...change } : p)))
    const pieces = parts.reduce((sum, p) => sum + (Number(p.quantity) || 0), 0)
    const setReady = parts.length > 0 && parts.every((p) => p.catalog_item_id && Number(p.quantity) >= 1)
        && new Set(parts.map((p) => p.catalog_item_id)).size === parts.length
    const cleanName = product.name.replace(/\s*\d+\s*ml\b/i, "").trim()
    const [newItem, setNewItem] = React.useState({
        name: cleanName,
        size: product.size_ml === 5 || product.size_ml === 15 ? String(product.size_ml) : "",
        price: "1500",
    })

    const save = useAction(
        () =>
            unwrap(api.POST("/api/v1/supplier/products/{product_id}/match", {
                params: { path: { product_id: product.id } },
                body:
                    choice === "existing" ? { parts: [{ catalog_item_id: itemId, quantity: 1 }] }
                        : choice === "set" ? { parts: parts.map((p) => ({ catalog_item_id: p.catalog_item_id, quantity: Number(p.quantity) })) }
                        : choice === "personal" ? { not_for_business: true }
                            : { new_item: { name: newItem.name.trim(), size_ml: newItem.size ? (Number(newItem.size) as 5 | 15) : null, unit_price: Number(newItem.price) } },
            })),
        choice === "personal" ? "Marked as not for business" : "Matched",
    )

    const options: { value: Choice; label: string; hint: string }[] = [
        { value: "existing", label: "A remedy we sell", hint: "Pick it from the catalog" },
        { value: "set", label: "A set of remedies", hint: "Several bottles sold as one, like the Golden Line set" },
        { value: "new", label: "New to the catalog", hint: "Add it with a selling price" },
        { value: "personal", label: "Not for business", hint: "Personal use; never counted" },
    ]

    return (
        <FormDialog open onOpenChange={onOpenChange} title={product.name}
            description={`Supplier product no. ${product.external_ref.replace(/^name:/, "")}${product.last_cost != null ? `, bought at ${rupees(product.last_cost)}` : ""}. You only need to do this once.`}
            disabled={(choice === "existing" && !itemId) || (choice === "set" && !setReady)} busy={save.isPending} onSubmit={() => save.mutateAsync(undefined)}>
            <div className="grid gap-2">
                {options.map((option) => (
                    <button key={option.value} type="button" onClick={() => setChoice(option.value)}
                        className={cn("press rounded-2xl border p-3 text-left transition-colors",
                            choice === option.value ? "border-primary/50 bg-primary/10" : "border-white/70 bg-white/40 dark:border-white/[0.08] dark:bg-white/[0.03]")}>
                        <div className="text-sm font-medium">{option.label}</div>
                        <div className="text-xs text-muted-foreground">{option.hint}</div>
                    </button>
                ))}
            </div>
            {choice === "existing" && (
                <Field label="Catalog remedy" hint={product.suggested_catalog_item_id ? "Suggested from the name and size" : undefined}>
                    <RemedySelect remedies={remedies} size={product.size_ml} value={itemId} onChange={setItemId} />
                </Field>
            )}
            {choice === "set" && (
                <div className="space-y-2">
                    <p className="text-xs text-muted-foreground">
                        What one set holds. Each bottle goes into stock, and the set price is shared equally
                        {product.last_cost != null && pieces > 0 ? `: ${rupees(Math.round(product.last_cost / pieces))} a bottle.` : "."}
                    </p>
                    {parts.map((part, index) => (
                        <div key={index} className="flex items-center gap-2">
                            <div className="min-w-0 flex-1">
                                <RemedySelect remedies={remedies} size={product.size_ml} value={part.catalog_item_id}
                                    onChange={(id) => setPart(index, { catalog_item_id: id })} />
                            </div>
                            <Input type="number" inputMode="numeric" min={1} step={1} required aria-label="How many in one set"
                                className="w-16 text-center" value={part.quantity} onChange={(e) => setPart(index, { quantity: e.target.value })} />
                            <Button type="button" size="icon" variant="ghost" aria-label="Remove this remedy" disabled={parts.length === 1}
                                onClick={() => setParts(parts.filter((_, i) => i !== index))}><X className="h-4 w-4" /></Button>
                        </div>
                    ))}
                    <Button type="button" variant="outline" className="w-full" onClick={() => setParts([...parts, { catalog_item_id: "", quantity: "1" }])}>
                        <Plus className="mr-1 h-4 w-4" /> Another remedy
                    </Button>
                </div>
            )}
            {choice === "new" && (
                <>
                    <Field label="Name in your catalog">
                        <Input required value={newItem.name} onChange={(e) => setNewItem({ ...newItem, name: e.target.value })} />
                    </Field>
                    <div className="grid grid-cols-2 gap-3">
                        <Field label="Sold as">
                            <NativeSelect value={newItem.size} onChange={(e) => setNewItem({ ...newItem, size: e.target.value })}>
                                <option value="5">5ml</option>
                                <option value="15">15ml</option>
                                <option value="">Per piece</option>
                            </NativeSelect>
                        </Field>
                        <Field label="Selling price (Rs)">
                            <Input type="number" inputMode="numeric" min={0} required value={newItem.price} onChange={(e) => setNewItem({ ...newItem, price: e.target.value })} />
                        </Field>
                    </div>
                </>
            )}
        </FormDialog>
    )
}
