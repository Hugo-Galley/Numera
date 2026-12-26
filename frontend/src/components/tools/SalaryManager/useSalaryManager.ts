
import { useSalaryData } from "./useSalaryData"

/** Assemble l'état, les chargements et les actions de SalaryManager. */
export function useSalaryManager(refreshKey = 0) {
  const salaryData = useSalaryData(refreshKey)
  return { ...salaryData }
}

export type SalaryManagerCtx = ReturnType<typeof useSalaryManager>
