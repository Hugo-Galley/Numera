/** isOneOf : accepte une valeur de la liste, refuse le reste (y compris null). */
import { isOneOf } from "@/lib/guards"

describe("isOneOf", () => {
  const KINDS = ["a", "b"] as const
  it("reconnaît une valeur de la liste et la type", () => {
    const value: string = "a"
    expect(isOneOf(KINDS, value)).toBe(true)
  })
  it("refuse une valeur inconnue, null ou undefined", () => {
    expect(isOneOf(KINDS, "c")).toBe(false)
    expect(isOneOf(KINDS, null)).toBe(false)
    expect(isOneOf(KINDS, undefined)).toBe(false)
  })
})
