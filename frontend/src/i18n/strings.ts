/**
 * Text the browser must produce itself (the backend sends its own friendly texts for API errors).
 * The Telugu, Hindi, Tenglish and Hinglish wording was written by an AI assistant and needs native-speaker review.
 */
export type Language = "English" | "Telugu" | "Hindi" | "Tenglish" | "Hinglish";
export const LANGUAGES: Language[] = ["English", "Telugu", "Hindi", "Tenglish", "Hinglish"];

export function toLanguage(value: string | undefined): Language {
  return (LANGUAGES as string[]).includes(value ?? "") ? (value as Language) : "English";
}

type Table = Record<Language, string>;

export const ERROR_TEXT: Record<"offline" | "timeout" | "bad_response" | "unexpected", Table> = {
  offline: {
    English: "I can't reach the server right now. Please check your connection and try again.",
    Telugu: "ప్రస్తుతం సర్వర్‌ను చేరుకోలేకపోతున్నాను. దయచేసి మీ కనెక్షన్‌ను తనిఖీ చేసి మళ్లీ ప్రయత్నించండి.",
    Hindi: "मैं अभी सर्वर तक नहीं पहुँच पा रहा हूँ। कृपया अपना कनेक्शन जाँचें और फिर से प्रयास करें।",
    Tenglish: "Ippudu server ni cheraleka potunnanu. Dayachesi mee connection check chesi malli prayatninchandi.",
    Hinglish: "Main abhi server tak nahi pahunch pa raha hoon. Kripya apna connection check karke phir se koshish karein.",
  },
  timeout: {
    English: "This is taking longer than expected. Please try again in a moment.",
    Telugu: "దీనికి ఊహించిన దానికంటే ఎక్కువ సమయం పడుతోంది. దయచేసి కొద్దిసేపటి తర్వాత మళ్లీ ప్రయత్నించండి.",
    Hindi: "इसमें अपेक्षा से अधिक समय लग रहा है। कृपया थोड़ी देर बाद फिर से प्रयास करें।",
    Tenglish: "Idi anukunna daani kante ekkuva time teesukuntondi. Dayachesi konchem sepu tarvata malli prayatninchandi.",
    Hinglish: "Ismein umeed se zyada time lag raha hai. Kripya thodi der baad phir se koshish karein.",
  },
  bad_response: {
    English: "Sorry, I received a reply I couldn't read. Please try again.",
    Telugu: "క్షమించండి, నేను చదవలేని సమాధానం వచ్చింది. దయచేసి మళ్లీ ప్రయత్నించండి.",
    Hindi: "क्षमा करें, मुझे ऐसा उत्तर मिला जिसे मैं पढ़ नहीं सका। कृपया फिर से प्रयास करें।",
    Tenglish: "Kshaminchandi, nenu chadavaleni samadhanam vachchindi. Dayachesi malli prayatninchandi.",
    Hinglish: "Maaf kijiye, mujhe aisa jawab mila jo main padh nahi paaya. Kripya phir se koshish karein.",
  },
  unexpected: {
    English: "Sorry, something went wrong. Please try again.",
    Telugu: "క్షమించండి, ఏదో తప్పు జరిగింది. దయచేసి మళ్లీ ప్రయత్నించండి.",
    Hindi: "क्षमा करें, कुछ गड़बड़ हो गई। कृपया फिर से प्रयास करें।",
    Tenglish: "Kshaminchandi, edo thappu jarigindi. Dayachesi malli prayatninchandi.",
    Hinglish: "Maaf kijiye, kuch gadbad ho gayi. Kripya phir se koshish karein.",
  },
};

export const WAIT_TEXT: Table = {
  English: "You can send again in {n} s.",
  Telugu: "మీరు {n} సెకన్లలో మళ్లీ పంపవచ్చు.",
  Hindi: "आप {n} सेकंड में फिर से भेज सकते हैं।",
  Tenglish: "Meeru {n} seconds lo malli pampavachu.",
  Hinglish: "Aap {n} second mein phir se bhej sakte hain.",
};

export const SESSION_EXPIRED_TEXT: Table = {
  English: "Your previous conversation expired, so I started a new one.",
  Telugu: "మీ మునుపటి సంభాషణ గడువు ముగిసింది, కాబట్టి కొత్తది ప్రారంభించాను.",
  Hindi: "आपकी पिछली बातचीत की अवधि समाप्त हो गई थी, इसलिए मैंने नई शुरू की है।",
  Tenglish: "Mee mundu sambhashana gaduvu mugisindi, kabatti kotta sambhashana modalupettanu.",
  Hinglish: "Aapki pichli baatcheet expire ho gayi thi, isliye maine nayi shuru ki hai.",
};

/** Interface labels. English only for now (the widget cannot know the visitor's language before the first message). */
export const UI = {
  title: "NioLakshmi",
  subtitle: "Online assistant",
  subtitleOffline: "Offline",
  launcherLabel: "Open the NioLakshmi chat",
  minimizeLabel: "Minimize the NioLakshmi chat",   // the launcher while the window is open (distinct from the header's "Close chat")
  closeLabel: "Close chat",
  newConversation: "New conversation",
  newConversationShort: "New",
  inputLabel: "Your message",
  inputPlaceholder: "Type your message...",
  send: "Send",
  retry: "Try again",
  dismiss: "Dismiss",
  typing: "NioLakshmi is typing",
  suggestionsLabel: "Suggested questions",
  chatRegion: "Conversation",
  windowLabel: "NioLakshmi chat",
} as const;

/** Shown as the first assistant message; invites questions in all five language styles. */
export const WELCOME_GREETING =
  "Hello! I'm NioLakshmi. I'm here to help you explore loans, understand financial products, and find the right financial solutions for your needs. How can I help you today?";
export const WELCOME_HINT = "మీరు తెలుగులో అడగవచ్చు · आप हिंदी में पूछ सकते हैं · Tenglish / Hinglish bhi chalega.";
export const WELCOME_TEXT = `${WELCOME_GREETING}\n${WELCOME_HINT}`;

export function format(template: string, values: Record<string, string | number>): string {
  return template.replace(/\{(\w+)\}/g, (_, key: string) => String(values[key] ?? ""));
}
