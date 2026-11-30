import { http } from '@/lib/http'

/** Matches `CurrentUser` in backend/app/auth/dependencies.py. */
export type Me = {
  id: string
  email: string
}

/** One function per backend route. Components call these, never fetch() directly. */
export const api = {
  getMe: () => http.get<Me>('/me'),
}
