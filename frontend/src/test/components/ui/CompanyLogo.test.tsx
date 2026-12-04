import { fireEvent, render, screen } from "@testing-library/react"
import { CompanyLogo } from "@/components/ui/CompanyLogo"

describe("CompanyLogo", () => {
  it("une image en échec n'est pas retentée quand le composant est remonté", () => {
    const first = render(<CompanyLogo logo="si:remount-test" name="Remount" decorative fallback={<span>repli</span>} />)
    fireEvent.error(screen.getByRole("presentation"))
    expect(screen.getByText("repli")).toBeInTheDocument()
    first.unmount()

    // Liste de résultats rafraîchie : nouveau montage, même logo
    render(<CompanyLogo logo="si:remount-test" name="Remount" decorative fallback={<span>repli</span>} />)
    expect(screen.queryByRole("presentation")).not.toBeInTheDocument()
    expect(screen.getByText("repli")).toBeInTheDocument()
  })
})
