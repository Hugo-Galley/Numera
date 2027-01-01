---
name: numera-frontend
description: Procédures et standards UI/UX pour le frontend Numera (React, Tailwind, shadcn/ui, Recharts) : ajouter une page, un onglet du dashboard, un graphique, un formulaire, gérer le mode confidentialité. À charger dès qu'on édite frontend/src/.
---

# Numera frontend — procédures et design

Conventions techniques : `frontend/src/CLAUDE.md` (à lire d'abord). Chargement lent, cache de lecture, bundle : skill `numera-performance`.

## Identité visuelle

Esthétique sobre « entreprise légère », Tailwind 4 + shadcn. Palette : Slate (neutre), Emerald (revenus, gains), Rose (dépenses, pertes), Amber (alertes), primaire bleu/slate profond (`--primary`). Titres et valeurs KPI en `font-black`. Contenu principal centré en `max-w-7xl`, espacements `gap-4`/`gap-6`, `space-y-4`. Thèmes clair/sombre via `UIProvider` : palettes inversées par variables CSS, donc pas de variantes `dark:` (voir `frontend/src/CLAUDE.md`).

## Présentation des données financières

- `formatCurrency(amount, currency)` partout (axes : `formatCompactCurrency`, pourcentages : `formatRate`) ; texte FR au tutoiement, titres en casse de phrase ; montants colorés (Emerald/Rose) plutôt que seulement signés ; alignés à droite dans les tables.
- Mode confidentialité : automatique (`lib/privacyScanner.ts` masque tout texte, `title` ou `aria-label` qui ressemble à un montant) ; `amount-blur` seulement pour forcer le masquage d'une valeur non détectable (pourcentage, nombre de parts), `data-privacy-ignore` pour exclure une zone.
- `Card` pour grouper, `Badge` pour statuts/catégories, `Button` variants `default|outline|ghost|destructive`, icônes `lucide-react` (`h-4 w-4` en ligne, `h-5 w-5` en carte).
- États : `Skeleton` au chargement, état vide (icône + bouton d'action), `toast` (sonner) après chaque mutation.
- Pop-in légère : essentiel visible, facultatif replié avec son résumé (`components/forms/` : `FormSection`, `StepGuide`, `LearnMore` ; règle complète dans `frontend/src/CLAUDE.md`). Modèles : `pages/Accounts/AccountFields.tsx` (sections), `components/recurring/BenefitDialog.tsx` (étapes à la création, sections à la modification).
- Mobile-first : masquer/adapter colonnes de tables et grilles avec les classes responsive.

## Ajouter une page

1. `src/pages/<Nom>.tsx` ; au-delà de 350 lignes, dossier `src/pages/<Nom>/` : `index.tsx` (composition, retours anticipés), hooks `use<Nom>*.ts` (état, chargement, actions), un composant par section ou dialogue recevant `ctx` (modèle : `pages/AccountDetail/`).
2. Route dans `App.tsx` (à l'intérieur du bloc `ProtectedRoute`/`AppLayout`).
3. Entrée dans la Sidebar (`components/layout/Sidebar.tsx`) et dans l'Omnibox (`components/layout/Omnibox/`, ⌘K) pour qu'elle soit découvrable.
4. Données via les fonctions de `lib/api/<domaine>.ts` (une par route, ex. `getAccounts<Account[]>()`, `patchAccountsById(id, body)`, `getTransactions<T>("?limit=10")`) ; une route nouvelle y ajoute sa fonction. Un fichier à télécharger a aussi sa fonction (`downloadExportTransactionsCsv`, qui passe par `api.download`). Jamais de calcul de KPI dans le composant.

## Ajouter un onglet au Dashboard

Créer `components/dashboard/tabs/<Nom>Tab.tsx` (onglets actuels : Overview, History, Budgets, Insights, Investments, Merchants, Projections, Subscriptions), brancher les données dans `useDashboardData.ts` (un `safeLoad` par endpoint) et déclarer l'onglet dans `pages/Dashboard.tsx`.

## Ajouter un graphique

`recharts` dans `ChartContainer` (`components/analytics/ChartContainer.tsx`, à la place de `ResponsiveContainer`, avec `label` = titre du graphique ou `decorative`), couleurs de la palette, `Tooltip` et légende toujours présents, valeurs formatées via `formatCurrency`. Répartition en catégories (comptes, classes d'actifs, secteurs, treemap) : `categoryColor(index, name)` de `lib/chartPalette.ts`, teintes lisibles dans les deux thèmes, « Non classé » toujours gris neutre ; graduation d'axe en montant compact (`formatCompactCurrency` de `lib/utils.ts`, « 14 k € ») pour qu'elle ne soit jamais coupée. Rendre les éléments cliquables pour naviguer vers la vue filtrée quand elle existe. Sankey / treemap / simulateur : `components/analytics/`. Carte du monde : `components/ui/WorldMap.tsx` (`react-simple-maps` 5, survol en CSS dans `styles.css`).

## React 19

Version 19 : `ref` est une prop ordinaire (pas de `forwardRef` dans le code nouveau), pas de `defaultProps` / `propTypes`, `useRef` avec valeur initiale, `React.JSX`. Détail et exceptions : `frontend/src/CLAUDE.md`. Une montée de version de `react` ou `recharts` : vérifier l'override `react-is` de `package.json`.

## Pages à connaître

- `Tools.tsx` : gestion du salaire (`SalaryManager`) et calendrier de télétravail (`TelecommutingCalendar`).
- `Settings.tsx` : vrais réglages seulement, 4 onglets (Général, Notifications, Sécurité, Données), cartes dans `components/settings/`. Ce qui se manipule souvent n'y va pas.
- `Classement.tsx` (`/classement`, groupe Gestion) : catégories, tags, règles (`components/classement/` ; formulaire `RulesTab/RuleDialog`, partagé avec le Centre d'Actions).
- Import CSV : `components/import/ImportFlow` dans `ImportDialog`, ouvert depuis la page d'un compte (ou `/accounts?import=1`).
- `Audit.tsx` : Centre d'Actions (voir `docs/ACTION_CENTER.md`) ; `?vue=virements` = revue des virements internes (`components/audit/TransferReview`).
- `pages/Accounts/` : liste des comptes avec `AccountVerificationBanner` (met à jour `last_verified_at`) et onglets par type (`AccountTypeTabs` : Tous, Courants, Épargne, Investissement avec l'assurance vie, Crédits ; filtre côté client, onglet masqué sans compte).
- `pages/Investments/` : vue globale en 4 onglets `?tab=` (overview, performance, exposure, funds) ; une information = un seul bloc (secteurs et pays seulement dans `PortfolioBreakdown`, onglet Exposition, la carte du monde y est la vue Pays). Positions, Point Zéro, profils ETF : page du compte (`HoldingsTable`, `PointZeroModal`, `CustomEtfModal`, `SecuritySearchInput`).

## Validation

`cd frontend && npm test && npm run build` (Vitest, puis `tsc` app + tests et `vite build`, 0 erreur de types actuellement) ; `npm run typecheck` pour tsc seul. Un composant ou un bug corrigé reçoit son test `src/test/<chemin miroir>/X.test.tsx` (conventions : `frontend/src/CLAUDE.md` § Vérification, procédures : skill `numera-testing`). Puis contrôle manuel : mode confidentialité, thème sombre, largeur mobile. Si `vite.config.ts` ou le découpage du bundle change : contrôle aussi le **build** (`vite preview`) sur une page à graphiques, les cycles de chunks ne plantent qu'en production (skill `numera-performance`, § Bundle).
