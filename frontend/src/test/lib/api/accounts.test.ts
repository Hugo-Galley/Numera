import * as accounts from "@/lib/api/accounts"
import { BODY, describeApiCases } from "@/test/support/apiCases"

describeApiCases("accounts", accounts, [
  { fn: "getAccounts", method: "GET", path: "/accounts" },
  { fn: "postAccounts", args: [BODY], method: "POST", path: "/accounts", body: BODY },
  { fn: "deleteAccountsById", args: [7], method: "DELETE", path: "/accounts/7" },
  { fn: "getAccountsById", args: [7], method: "GET", path: "/accounts/7" },
  { fn: "patchAccountsById", args: [7, BODY], method: "PATCH", path: "/accounts/7", body: BODY },
  { fn: "postBalanceSnapshots", args: [BODY], method: "POST", path: "/balance-snapshots", body: BODY },
  { fn: "postBalanceSnapshotsSetZeroPoint", args: [BODY], method: "POST", path: "/balance-snapshots/set-zero-point", body: BODY },
  { fn: "deleteBalanceSnapshotsById", args: [7], method: "DELETE", path: "/balance-snapshots/7" },
  { fn: "patchBalanceSnapshotsById", args: [7, BODY], method: "PATCH", path: "/balance-snapshots/7", body: BODY },
  { fn: "getLoansByAccountById", args: [7], method: "GET", path: "/loans/by-account/7" },
  { fn: "postAccountsReconcile", args: [7, BODY], method: "POST", path: "/accounts/7/reconcile", body: BODY },
  { fn: "postAccountsVerify", args: [7, BODY], method: "POST", path: "/accounts/7/verify", body: BODY },
  { fn: "getConnections", args: [], method: "GET", path: "/connections" },
  { fn: "getConnectionsSettings", args: [], method: "GET", path: "/connections/settings" },
  { fn: "putConnectionsSettings", args: [BODY], method: "PUT", path: "/connections/settings", body: BODY },
  { fn: "putConnectionsById", args: [7, BODY], method: "PUT", path: "/connections/7", body: BODY },
  { fn: "deleteConnectionsById", args: [7], method: "DELETE", path: "/connections/7" },
  { fn: "postConnectionsSync", args: [7], method: "POST", path: "/connections/7/sync" },
])
