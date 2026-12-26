
import { useCalendarData } from "./useCalendarData"

/** Assemble l'état, les chargements et les actions de Calendar. */
export function useCalendar(embedded: boolean, refreshKey = 0) {
  const calendarData = useCalendarData(refreshKey)
  return { embedded, ...calendarData }
}

export type CalendarCtx = ReturnType<typeof useCalendar>
