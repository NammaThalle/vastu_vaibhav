import type { PaymentMethod, PropertyStatus, PropertyType, ReferralSource } from "@/lib/api/client"

const rupeeFormat = new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", maximumFractionDigits: 0 })

export function rupees(amount: number): string {
    return rupeeFormat.format(amount)
}

/** Dates arrive as YYYY-MM-DD; format without timezone shifts. */
export function shortDate(value?: string | null): string {
    if (!value) return ""
    const [y, m, d] = value.slice(0, 10).split("-").map(Number)
    return new Date(y, m - 1, d).toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" })
}

/** A catalog item as people read it: "Toilet Blocker 5ml", or just the name for an item sold per piece. */
export function itemLabel(item: { name: string; size_ml?: number | null }): string {
    return item.size_ml ? `${item.name} ${item.size_ml}ml` : item.name
}

export function todayIso(): string {
    const now = new Date()
    const local = new Date(now.getTime() - now.getTimezoneOffset() * 60_000)
    return local.toISOString().slice(0, 10)
}

export const STATUS_LABELS: Record<PropertyStatus, string> = {
    enquiry: "Enquiry",
    in_progress: "In progress",
    payment_due: "Payment due",
    closed: "Closed",
}

export const PROPERTY_TYPES: Record<PropertyType, string> = {
    apartment: "Apartment / Flat",
    house: "House",
    shop: "Shop",
    office: "Office",
    factory: "Factory",
    plot: "Plot / Land",
    other: "Other",
}

export const PAYMENT_METHODS: Record<PaymentMethod, string> = {
    upi: "UPI / GPay",
    cash: "Cash",
    bank_transfer: "Bank transfer",
    cheque: "Cheque",
}

export const REFERRAL_SOURCES: Record<ReferralSource, string> = {
    bni: "BNI",
    bbb: "BBB",
    word_of_mouth: "Word of mouth",
    other: "Other",
}

export function telLink(phone: string): string {
    return `tel:${phone.replace(/[^\d+]/g, "")}`
}

export function whatsappLink(phone: string, message?: string): string {
    const digits = phone.replace(/\D/g, "")
    const number = digits.length === 10 ? `91${digits}` : digits
    return `https://wa.me/${number}${message ? `?text=${encodeURIComponent(message)}` : ""}`
}

/** How long ago a moment was, in words: minutes, hours, then days. */
export function ago(iso: string): string {
    const minutes = Math.round((Date.now() - new Date(iso).getTime()) / 60000)
    if (minutes < 2) return "just now"
    if (minutes < 60) return `${minutes} minutes ago`
    const hours = Math.round(minutes / 60)
    if (hours < 36) return `${hours} hour${hours === 1 ? "" : "s"} ago`
    return `${Math.round(hours / 24)} days ago`
}
