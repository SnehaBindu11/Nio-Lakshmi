export type ChatStatus = "answered" | "partial" | "fallback" | "conflict" | "clarification" | "smalltalk";

export interface ChatResponse {
  session_id: string;
  answer: string;
  detected_language: string;
  status: ChatStatus;
  faq_ids: string[];
  session_expired: boolean;
}

export interface ResetResponse {
  status: "reset";
  session_id: string;
  previous_session_found: boolean;
}

/** Shape of every error body the backend returns. `message` is already friendly and in the user's language. */
export interface ApiErrorBody {
  status: "error";
  error_code: string;
  message: string;
  retryable: boolean;
}

/** The backend answered with an error. */
export class ApiError extends Error {
  readonly kind = "api" as const;
  constructor(
    message: string,
    readonly code: string,
    readonly httpStatus: number,
    readonly retryable: boolean,
    readonly retryAfterSeconds?: number,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

/** The backend could not be reached or did not answer in a usable way. */
export class NetworkError extends Error {
  readonly kind = "network" as const;
  constructor(readonly reason: "offline" | "timeout" | "bad_response") {
    super(reason);
    this.name = "NetworkError";
  }
}

export type ChatFailure = ApiError | NetworkError;
