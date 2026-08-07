"use client"

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { toast } from "sonner"

import { api, unwrap, type Report } from "@/lib/api/client"
import { reminderMessage } from "@/lib/documents"
import { rupees } from "@/lib/format"

export const keys = {
    me: ["me"] as const,
    home: ["home"] as const,
    clients: ["clients"] as const,
    client: (id: string) => ["client", id] as const,
    property: (id: string) => ["property", id] as const,
    catalog: (all = false) => ["catalog", all] as const,
    catalogGroups: ["catalog-groups"] as const,
    devtas: ["devtas"] as const,
    report: (name: string, from: string, to: string) => ["report", name, from, to] as const,
    itemUsage: (id: string) => ["catalog-usage", id] as const,
    users: ["users"] as const,
    stock: ["stock"] as const,
    supplierOrders: ["supplier-orders"] as const,
    supplierOrder: (id: string) => ["supplier-order", id] as const,
    supplierProducts: (unmatchedOnly: boolean) => ["supplier-products", unmatchedOnly] as const,
    config: ["config"] as const,
    backupStatus: ["backup-status"] as const,
}

export const useMe = () => useQuery({ queryKey: keys.me, queryFn: () => unwrap(api.GET("/api/v1/login/me")), retry: false })
export const useHome = () => useQuery({ queryKey: keys.home, queryFn: () => unwrap(api.GET("/api/v1/home")) })
export const useClients = () => useQuery({ queryKey: keys.clients, queryFn: () => unwrap(api.GET("/api/v1/clients")) })

export const useClient = (id: string) =>
    useQuery({
        queryKey: keys.client(id),
        queryFn: () => unwrap(api.GET("/api/v1/clients/{client_id}", { params: { path: { client_id: id } } })),
        enabled: Boolean(id),
    })

export const useProperty = (id: string) =>
    useQuery({
        queryKey: keys.property(id),
        queryFn: () => unwrap(api.GET("/api/v1/properties/{property_id}", { params: { path: { property_id: id } } })),
        enabled: Boolean(id),
    })

export const useBackupStatus = () =>
    useQuery({ queryKey: keys.backupStatus, queryFn: () => unwrap(api.GET("/api/v1/backups/status")), refetchInterval: 5 * 60_000 })

export const useReport = (name: string, from: string, to: string) =>
    useQuery({
        queryKey: keys.report(name, from, to),
        // The route can also answer with a PDF or CSV, which hides the JSON type from the generated client.
        queryFn: () => unwrap(api.GET("/api/v1/reports/{name}", { params: { path: { name }, query: { from, to } } })) as Promise<Report>,
    })

export const useCatalogGroups = () =>
    useQuery({ queryKey: keys.catalogGroups, queryFn: () => unwrap(api.GET("/api/v1/catalog/groups")) })

export const useDevtas = () =>
    useQuery({ queryKey: keys.devtas, queryFn: () => unwrap(api.GET("/api/v1/devtas")) })

export const useCatalog = (includeInactive = false) =>
    useQuery({
        queryKey: keys.catalog(includeInactive),
        queryFn: () => unwrap(api.GET("/api/v1/catalog", { params: { query: { include_inactive: includeInactive } } })),
    })

export const useItemUsage = (id: string) =>
    useQuery({
        queryKey: keys.itemUsage(id),
        queryFn: () => unwrap(api.GET("/api/v1/catalog/{item_id}/usage", { params: { path: { item_id: id } } })),
        enabled: Boolean(id),
    })

// While a supplier sync runs, check every 2 seconds so its progress bar moves and new orders show up.
export const useStock = () =>
    useQuery({
        queryKey: keys.stock,
        queryFn: () => unwrap(api.GET("/api/v1/stock")),
        refetchInterval: (query) => (query.state.data?.sync.running ? 2000 : false),
    })

export const useSupplierOrders = () =>
    useQuery({ queryKey: keys.supplierOrders, queryFn: () => unwrap(api.GET("/api/v1/supplier/orders")) })

export const useSupplierOrder = (id: string) =>
    useQuery({
        queryKey: keys.supplierOrder(id),
        queryFn: () => unwrap(api.GET("/api/v1/supplier/orders/{order_id}", { params: { path: { order_id: id } } })),
        enabled: Boolean(id),
    })

export const useSupplierProducts = (unmatchedOnly = false) =>
    useQuery({
        queryKey: keys.supplierProducts(unmatchedOnly),
        queryFn: () => unwrap(api.GET("/api/v1/supplier/products", { params: { query: { unmatched_only: unmatchedOnly } } })),
    })

export const useUsers = () => useQuery({ queryKey: keys.users, queryFn: () => unwrap(api.GET("/api/v1/users")) })

export const useAppConfig = () =>
    useQuery({
        queryKey: keys.config,
        queryFn: () => unwrap(api.GET("/api/v1/config")) as Promise<Record<string, Record<string, string>>>,
        staleTime: Infinity,
    })

/**
 * A mutation that shows a toast and then refreshes everything, since any money
 * change moves balances on the home, client and property screens at once.
 */
export function useAction<TArgs, TResult>(fn: (args: TArgs) => Promise<TResult>, success?: string) {
    const queryClient = useQueryClient()
    return useMutation({
        mutationFn: fn,
        onSuccess: () => {
            if (success) toast.success(success)
            return queryClient.invalidateQueries()
        },
        onError: (error: Error) => toast.error(error.message),
    })
}

/** WhatsApp reminder text for a balance, with the payment details from the app settings. */
export function useReminderText() {
    const config = useAppConfig().data
    return (clientName: string, label: string, balance: number) =>
        reminderMessage({
            clientName,
            label,
            balance: rupees(balance),
            business: config?.project?.name ?? "Shree Vastu Vaibhav",
            upiId: config?.payment?.upiId || undefined,
            gpay: config?.contact?.gpayPhone || undefined,
        })
}
