import { act, renderHook } from "@testing-library/react"
import { useRemScale } from "@/hooks/useRemScale"

const sources = import.meta.glob<string>("/src/**/*.tsx", { query: "?raw", import: "default", eager: true })

describe("useRemScale", () => {
  afterEach(() => {
    document.documentElement.style.fontSize = ""
  })

  it("vaut 1 à la taille normale", () => {
    document.documentElement.style.fontSize = "16px"
    expect(renderHook(() => useRemScale()).result.current).toBe(1)
  })

  it("suit la taille de base quand la fenêtre change", () => {
    document.documentElement.style.fontSize = "16px"
    const { result } = renderHook(() => useRemScale())
    document.documentElement.style.fontSize = "12.8px"
    act(() => void window.dispatchEvent(new Event("resize")))
    expect(result.current).toBeCloseTo(0.8)
  })

  it("aucun anneau au rayon figé : il serait coupé par son cadre en affichage compact", () => {
    const radii = Object.entries(sources)
      .filter(([path]) => !path.startsWith("/src/test/"))
      .flatMap(([path, code]) => [...code.matchAll(/(?:inner|outer)Radius=\{([^}]*)\}/g)].map((m) => ({ path, value: m[1] })))
    expect(radii.length).toBeGreaterThan(0)
    expect(radii.filter((r) => !r.value.includes("remScale"))).toEqual([])
  })
})
