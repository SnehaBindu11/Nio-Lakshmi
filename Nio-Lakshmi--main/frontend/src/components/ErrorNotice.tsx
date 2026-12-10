import type { ChatError } from "../hooks/useChat";
import { UI, WAIT_TEXT, format, type Language } from "../i18n/strings";

interface Props {
  error: ChatError;
  cooldown: number;
  language: Language;
  onRetry: () => void;
  onDismiss: () => void;
}

/** Friendly error banner. Timeout, daily-limit and rate-limit texts come from the backend in the user's language. */
export default function ErrorNotice({ error, cooldown, language, onRetry, onDismiss }: Props) {
  const canRetry = error.retryable && !!error.failedText && cooldown === 0;
  return (
    <div role="alert" data-testid="error-notice" data-code={error.code} className="border-t border-amber-300 bg-amber-50 px-3 py-2 text-sm text-amber-950">
      <p className="[overflow-wrap:anywhere]">{error.message}</p>
      {cooldown > 0 && <p className="mt-1 font-medium" data-testid="cooldown">{format(WAIT_TEXT[language], { n: cooldown })}</p>}
      <div className="mt-2 flex gap-2">
        {canRetry && (
          <button type="button" onClick={onRetry} className="min-h-11 rounded-lg bg-amber-700 px-4 font-medium text-white hover:bg-amber-800 focus:outline-none focus-visible:ring-2 focus-visible:ring-amber-400">
            {UI.retry}
          </button>
        )}
        <button type="button" onClick={onDismiss} className="min-h-11 rounded-lg border border-amber-700 px-4 font-medium hover:bg-amber-100 focus:outline-none focus-visible:ring-2 focus-visible:ring-amber-400">
          {UI.dismiss}
        </button>
      </div>
    </div>
  );
}
