import * as loans from "@/lib/api/loans"
import { BODY, describeApiCases } from "@/test/support/apiCases"

describeApiCases("loans", loans, [
  { fn: "getLoans", args: [], method: "GET", path: "/loans" },
  { fn: "getLoansPrepayOrInvest", args: [7, "?amount=1000"], method: "GET", path: "/loans/7/prepay-or-invest", query: "?amount=1000" },
  { fn: "patchLoansById", args: [7, BODY], method: "PATCH", path: "/loans/7", body: BODY },
  { fn: "postLoans", args: [BODY], method: "POST", path: "/loans", body: BODY },
  { fn: "getLoansSchedule", args: [7], method: "GET", path: "/loans/7/schedule" },
  { fn: "getLoansScheduleYears", args: [7], method: "GET", path: "/loans/7/schedule/years" },
  { fn: "postLoansSimulatePrepayment", args: [7, BODY], method: "POST", path: "/loans/7/simulate-prepayment", body: BODY },
  { fn: "postLoansPrepayments", args: [7, BODY], method: "POST", path: "/loans/7/prepayments", body: BODY },
  { fn: "deleteLoansPrepaymentsById", args: [7, 8], method: "DELETE", path: "/loans/7/prepayments/8" },
  { fn: "deleteLoansById", args: [7], method: "DELETE", path: "/loans/7" },
])
