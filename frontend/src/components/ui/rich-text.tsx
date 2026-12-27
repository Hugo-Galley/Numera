import { cloneElement, Fragment, type ReactElement } from "react"

/**
 * Phrase traduite avec mise en forme : « reste <strong>positif</strong> » + `{ strong: <strong /> }`.
 * Balises sans imbrication ni attribut ; une balise non déclarée s'affiche telle quelle (jamais de HTML interprété).
 * Remplace `Trans` de react-i18next, dont l'analyseur HTML pesait 5 kB pour ce seul besoin.
 */
export function RichText({ text, components }: { text: string; components: Record<string, ReactElement> }) {
  // Découpe avec groupes capturés : [texte, balise, contenu, texte, balise, contenu, …, texte]
  const parts = text.split(/<(\w+)>(.*?)<\/\1>/s)
  return parts.map((part, i) => {
    if (i % 3 === 0) return <Fragment key={i}>{part}</Fragment>
    if (i % 3 === 1) return null
    const tag = parts[i - 1]
    return tag in components ? cloneElement(components[tag], { key: i }, part) : `<${tag}>${part}</${tag}>`
  })
}
