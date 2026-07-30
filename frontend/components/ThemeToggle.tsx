"use client"

import * as React from "react"
import { Moon, Sun } from "lucide-react"
import { useTheme } from "next-themes"

import { cn } from "@/lib/utils"

/** Light and dark only. The icons turn into each other, and the page colours fade rather than snap. */
export function ThemeToggle() {
    const { theme, setTheme } = useTheme()
    const [mounted, setMounted] = React.useState(false)
    React.useEffect(() => {
        setMounted(true)
        // A "system" choice saved before this button existed becomes light.
        if (theme === "system") setTheme("light")
    }, [theme, setTheme])
    const dark = mounted && theme === "dark"

    function toggle() {
        const root = document.documentElement
        root.classList.add("theme-fade")
        setTheme(dark ? "light" : "dark")
        window.setTimeout(() => root.classList.remove("theme-fade"), 500)
    }

    return (
        <button type="button" onClick={toggle} aria-label={dark ? "Switch to light mode" : "Switch to dark mode"}
            title={dark ? "Light mode" : "Dark mode"}
            className="press relative flex h-9 w-9 shrink-0 items-center justify-center overflow-hidden rounded-full text-muted-foreground transition-colors hover:bg-white/60 hover:text-foreground dark:hover:bg-white/[0.08]">
            <Sun className={cn("absolute h-[18px] w-[18px] transition-all duration-500 ease-out", dark ? "-rotate-90 scale-0 opacity-0" : "rotate-0 scale-100 opacity-100")} />
            <Moon className={cn("absolute h-[18px] w-[18px] transition-all duration-500 ease-out", dark ? "rotate-0 scale-100 opacity-100" : "rotate-90 scale-0 opacity-0")} />
        </button>
    )
}
