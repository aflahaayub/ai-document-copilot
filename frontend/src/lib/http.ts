import { env } from '@/lib/env'
import { supabase } from '@/lib/supabase'

// Chosen, not measured: long enough for a slow Supabase check on the backend, short enough
// that a hung request shows an error instead of loading forever. Chat streaming will need its own.
const TIMEOUT_MS = 15_000

/** Every failed backend call throws this. */
export class ApiError extends Error {
  /** The HTTP status, or null when no response arrived at all. */
  readonly status: number | null
  /** True when no response arrived: backend down, blocked by CORS, offline, or timed out. */
  readonly isNetworkError: boolean

  constructor(message: string, status: number | null) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.isNetworkError = status === null
  }
}

/** Any caught error as a sentence for the page. */
export function errorMessageOf(error: unknown): string {
  return error instanceof ApiError ? error.message : 'Something went wrong'
}

export async function accessToken(): Promise<string | null> {
  // getSession renews the token first if it has expired or is about to.
  const { data } = await supabase.auth.getSession()
  return data.session?.access_token ?? null
}

async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
  const headers: Record<string, string> = {}
  const token = await accessToken()
  if (token) headers.Authorization = `Bearer ${token}`
  if (body !== undefined) headers['Content-Type'] = 'application/json'

  let response: Response
  try {
    response = await fetch(`${env.apiBaseUrl}${path}`, {
      method,
      headers,
      body: body === undefined ? undefined : JSON.stringify(body),
      signal: AbortSignal.timeout(TIMEOUT_MS),
    })
  } catch (error) {
    // fetch only throws when no response arrived. For security, the browser doesn't tell
    // the page which reason it was (backend down, CORS, offline), except for our timeout.
    const timedOut = error instanceof DOMException && error.name === 'TimeoutError'
    throw new ApiError(
      timedOut ? `The server didn't answer within ${TIMEOUT_MS / 1000} seconds` : 'Could not reach the server',
      null,
    )
  }

  if (!response.ok) throw new ApiError(await errorMessage(response), response.status)
  // Not validated at runtime: the backend is ours and its routes declare their response types.
  return (await response.json()) as T
}

async function errorMessage(response: Response): Promise<string> {
  try {
    const detail = fastApiDetail(await response.json())
    if (detail) return detail
  } catch {
    // The body wasn't JSON; fall through to the generic message.
  }
  return `Request failed with status ${response.status}`
}

/** FastAPI errors look like {"detail": "Invalid or expired token"}. Returns that text, if present. */
export function fastApiDetail(data: unknown): string | null {
  if (typeof data === 'object' && data !== null && 'detail' in data && typeof data.detail === 'string') {
    return data.detail
  }
  return null
}

export const http = {
  get: <T>(path: string) => request<T>('GET', path),}
