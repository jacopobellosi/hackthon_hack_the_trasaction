import { useEffect, useState } from "react"

/** Hash routes: no router dependency, works on any static host. */
export const ROUTES = ["check", "platforms", "agents", "live"] as const
export type Route = (typeof ROUTES)[number]

function parse(hash: string): Route {
  const name = hash.replace(/^#\/?/, "").split(/[/?]/)[0]
  return (ROUTES as readonly string[]).includes(name) ? (name as Route) : "check"
}

export function hrefOf(route: Route): string {
  return route === "check" ? "#/" : `#/${route}`
}

export function useHashRoute(): Route {
  const [route, setRoute] = useState<Route>(() => parse(window.location.hash))
  useEffect(() => {
    const onChange = () => {
      setRoute(parse(window.location.hash))
      window.scrollTo({ top: 0 })
    }
    window.addEventListener("hashchange", onChange)
    return () => window.removeEventListener("hashchange", onChange)
  }, [])
  return route
}
