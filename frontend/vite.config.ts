import path from "node:path"
import { defineConfig } from "vite"
import react from "@vitejs/plugin-react"

export default defineConfig({
  plugins: [react()],
  resolve: {
    alias: {
      "@": path.resolve(import.meta.dirname, "./src"),
    },
  },
  build: {
    // vendor-charts (recharts + d3 + redux toolkit, ~480 Ko) est chargé à la demande, jamais à l'entrée : seuil relevé au-dessus de lui
    chunkSizeWarningLimit: 600,
    rolldownOptions: {
      output: {
        // Les bibliothèques changent rarement : des fichiers séparés gardent leur hash (donc le cache navigateur)
        // d'une version de l'application à l'autre, au lieu d'être renvoyés avec chaque mise à jour du code.
        codeSplitting: {
          // Seuls les modules qui correspondent au motif entrent dans le groupe : sinon Rolldown y ramène aussi leurs
          // dépendances et le chunk des graphiques, préchargé à l'entrée, avale des modules partagés. Contrepartie : les
          // dépendances de recharts sont listées ci-dessous ; une qui manque tombe dans un chunk de page, d'où un cycle
          // d'import (`TypeError … is not a function` en production uniquement, invisible en dev et dans les tests).
          includeDependenciesRecursively: false,
          groups: [
            { name: "vendor-react", test: /node_modules\/(react|react-dom|scheduler|react-is|prop-types|object-assign)\//, priority: 60 },
            { name: "vendor-router", test: /node_modules\/(react-router|react-router-dom|@remix-run)\//, priority: 50 },
            {
              name: "vendor-radix",
              test: /node_modules\/(@radix-ui|@floating-ui|aria-hidden|react-remove-scroll[^/]*|react-style-singleton|use-callback-ref|use-sidecar|get-nonce)\//,
              priority: 40,
            },
            { name: "vendor-charts", test: /node_modules\/(recharts|victory-vendor|d3-[a-z-]+|internmap|es-toolkit|eventemitter3|tiny-invariant|decimal\.js-light|@reduxjs|@standard-schema|redux|redux-thunk|react-redux|reselect|immer|use-sync-external-store)\//, priority: 30 },
            { name: "vendor-date", test: /node_modules\/date-fns\//, priority: 20 },
            // Utilitaires partagés par l'application et par les graphiques : hors du chunk des graphiques (sinon chargé dès l'entrée)
            // Icônes lucide : celles du chargement initial (`$initial`) dans un chunk préchargé, toutes les autres dans un seul
            // chunk à la demande. Sans ces groupes, chaque icône partagée par deux pages devient un chunk de ~0,2 kB gzip :
            // une soixantaine de fichiers dont l'en-tête gzip et les imports coûtaient ~10 kB de plus au total.
            { name: "icons-initial", test: /node_modules\/lucide-react\//, tags: ["$initial"], priority: 16 },
            { name: "icons", test: /node_modules\/lucide-react\//, priority: 15 },
            // Catalogues dont les trois langues se chargent toujours ensemble : un seul fichier compresse les clés communes
            { name: "banking", test: /i18n\/locales\/[a-z]+\/banking\.json$/, priority: 12 },
            { name: "onboarding", test: /i18n\/locales\/[a-z]+\/onboarding\.json$/, priority: 12 },
            // Champs et sections des formulaires, à la demande sur presque chaque page : un seul fichier au lieu d'une dizaine de
            // moins de 1 kB, dont les en-têtes et imports pesaient plus que le code. Rien ici ne doit servir au chargement initial.
            { name: "form-controls", test: /src\/components\/(ui\/(select|checkbox|switch|tabs|popover|table|separator)|forms\/\w+)\.tsx$/, priority: 11 },
            // Briques légères partagées par presque toutes les pages (page de connexion comprise) : un fichier à la demande au lieu
            // d'une douzaine de 200 à 550 octets. N'y mettre ni module du chargement initial, ni brique qui tire une bibliothèque.
            {
              name: "shared",
              test: /src\/(components\/ui\/(card|label|rich-text)|hooks\/(useSubmit|useIsMobile)|lib\/a11y|lib\/api\/(banking|classement|investments|loans|monthReview|reimbursements))\.tsx?$/,
              priority: 10,
            },
            { name: "vendor-ui", test: /node_modules\/(clsx|tailwind-merge|class-variance-authority)\//, priority: 10 },
          ],
        },
      },
    },
  },
  server: {
    host: true,
    port: 5173,
    allowedHosts: "all",
    // Même URL qu'en prod (/mcp via Nginx) pour le serveur MCP local
    proxy: {
      "/mcp": process.env.MCP_PROXY_TARGET ?? "http://localhost:8100",
    },
  }
})