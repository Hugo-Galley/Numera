/** Logger : écrit en développement, se tait en production. */
import { logger } from "@/lib/logger"

describe("logger", () => {
  afterEach(() => vi.unstubAllEnvs())

  it("écrit en développement", () => {
    vi.stubEnv("DEV", true)
    const spy = vi.spyOn(console, "error").mockImplementation(() => {})
    logger.error("boom", 1)
    expect(spy).toHaveBeenCalledWith("boom", 1)
    spy.mockRestore()
  })

  it("se tait en production", () => {
    vi.stubEnv("DEV", false)
    const error = vi.spyOn(console, "error").mockImplementation(() => {})
    const warn = vi.spyOn(console, "warn").mockImplementation(() => {})
    logger.error("boom")
    logger.warn("attention")
    expect(error).not.toHaveBeenCalled()
    expect(warn).not.toHaveBeenCalled()
    error.mockRestore()
    warn.mockRestore()
  })
})
