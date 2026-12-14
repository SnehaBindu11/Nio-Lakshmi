import { forwardRef, useState, type KeyboardEvent } from "react";
import { config } from "../config";
import { UI } from "../i18n/strings";

interface Props {
  disabled: boolean;     // a reply is pending or the rate limit cooldown is running
  onSend: (text: string) => void;
}

const InputArea = forwardRef<HTMLTextAreaElement, Props>(function InputArea({ disabled, onSend }, ref) {
  const [text, setText] = useState("");
  const trimmed = text.trim();
  const tooLong = text.length > config.maxMessageLength;
  const canSend = !disabled && trimmed.length > 0 && !tooLong;
  const showCounter = text.length >= config.maxMessageLength * 0.8;

  const submit = () => {
    if (!canSend) return;
    onSend(trimmed);
    setText("");
  };

  const onKeyDown = (event: KeyboardEvent<HTMLTextAreaElement>) => {
    // Enter sends, Shift+Enter inserts a newline. Never send while an input method (Telugu/Hindi keyboards, IME) is composing.
    if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault();
      submit();
    }
  };

  return (
    <form
      onSubmit={(event) => { event.preventDefault(); submit(); }}
      className="flex items-end gap-2 border-t border-slate-200 bg-white p-2"
      data-testid="input-form"
    >
      <div className="min-w-0 flex-1">
        <label htmlFor="nio-input" className="sr-only">{UI.inputLabel}</label>
        <textarea
          id="nio-input"
          ref={ref}
          value={text}
          onChange={(event) => setText(event.target.value)}
          onKeyDown={onKeyDown}
          rows={1}
          placeholder={UI.inputPlaceholder}
          maxLength={config.maxMessageLength + 50}  // lets the counter show an over-limit state instead of silently cutting text
          aria-invalid={tooLong}
          className="block max-h-32 min-h-11 w-full resize-none rounded-xl border border-slate-300 px-3 py-2 text-base focus:border-brand-hover
                     focus:outline-none focus:ring-2 focus:ring-brand-ring"
        />
        {showCounter && (
          <p className={`mt-1 text-xs ${tooLong ? "font-semibold text-red-700" : "text-slate-600"}`} data-testid="counter" aria-live="polite">
            {text.length} / {config.maxMessageLength}
          </p>
        )}
      </div>
      <button
        type="submit"
        disabled={!canSend}
        aria-label={UI.send}
        className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-accent-dark text-white transition-colors hover:bg-accent disabled:cursor-not-allowed
                   disabled:bg-slate-300 focus:outline-none focus-visible:ring-2 focus-visible:ring-brand-ring"
      >
        <svg viewBox="0 0 24 24" className="h-5 w-5" fill="currentColor" aria-hidden="true"><path d="M3.4 20.4 21 12 3.4 3.6 3.4 10l12.6 2-12.6 2z" /></svg>
      </button>
    </form>
  );
});

export default InputArea;
