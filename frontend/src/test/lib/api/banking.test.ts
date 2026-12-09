import * as banking from "@/lib/api/banking"
import { BODY, describeApiCases } from "@/test/support/apiCases"

describeApiCases("banking", banking, [
  { fn: "getBankingSettings", method: "GET", path: "/banking/settings" },
  { fn: "putBankingSettings", args: [BODY], method: "PUT", path: "/banking/settings", body: BODY },
  { fn: "getBankingAspsps", args: ["?country=FR"], method: "GET", path: "/banking/aspsps", query: "?country=FR" },
  { fn: "postBankingAuthorize", args: [BODY], method: "POST", path: "/banking/authorize", body: BODY },
  { fn: "postBankingSessions", args: [BODY], method: "POST", path: "/banking/sessions", body: BODY },
  { fn: "getBankingSessions", method: "GET", path: "/banking/sessions" },
  { fn: "deleteBankingSessionsById", args: [7], method: "DELETE", path: "/banking/sessions/7" },
  { fn: "getBankingLinks", method: "GET", path: "/banking/links" },
  { fn: "putBankingLinksById", args: [7, BODY], method: "PUT", path: "/banking/links/7", body: BODY },
  { fn: "deleteBankingLinksById", args: [7], method: "DELETE", path: "/banking/links/7" },
  { fn: "postBankingLinksSync", args: [7], method: "POST", path: "/banking/links/7/sync" },
])
