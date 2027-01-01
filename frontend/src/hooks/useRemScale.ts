import { useEffect, useState } from "react"

const readScale = () => (parseFloat(getComputedStyle(document.documentElement).fontSize) || 16) / 16

/**
 * Échelle de la taille de base (1 = 16 px ; 0.8 en affichage compact sur ordinateur, voir `styles.css`).
 * Pour les props Recharts qui n'acceptent que des pixels (rayon d'un anneau), dont le cadre est en rem.
 */
export function useRemScale(): number {
  const [scale, setScale] = useState(readScale)
  useEffect(() => {
    const update = () => setScale(readScale())
    window.addEventListener("resize", update)
    return () => window.removeEventListener("resize", update)
  }, [])
  return scale
}
