"""Friendly, safe error texts for end users in the five supported language styles.

The Telugu, Hindi, Tenglish and Hinglish wording was written by an AI assistant and needs native-speaker review.
No text here may mention providers, models, keys, internal errors or contact details.
"""

LANGUAGES = ("English", "Telugu", "Hindi", "Tenglish", "Hinglish")

MESSAGES: dict[str, dict[str, str]] = {
    "timeout": {
        "English": "Sorry, this is taking longer than expected. Please try again in a moment.",
        "Telugu": "క్షమించండి, దీనికి ఊహించిన దానికంటే ఎక్కువ సమయం పడుతోంది. దయచేసి కొద్దిసేపటి తర్వాత మళ్లీ ప్రయత్నించండి.",
        "Hindi": "क्षमा करें, इसमें अपेक्षा से अधिक समय लग रहा है। कृपया थोड़ी देर बाद फिर से प्रयास करें।",
        "Tenglish": "Kshaminchandi, idi anukunna daani kante ekkuva time teesukuntondi. Dayachesi konchem sepu tarvata malli prayatninchandi.",
        "Hinglish": "Maaf kijiye, ismein umeed se zyada time lag raha hai. Kripya thodi der baad phir se koshish karein.",
    },
    "busy": {
        "English": "I'm receiving a lot of questions right now. Please try again in a moment.",
        "Telugu": "ప్రస్తుతం నాకు చాలా ప్రశ్నలు వస్తున్నాయి. దయచేసి కొద్దిసేపటి తర్వాత మళ్లీ ప్రయత్నించండి.",
        "Hindi": "इस समय मुझे बहुत सारे प्रश्न मिल रहे हैं। कृपया थोड़ी देर बाद फिर से प्रयास करें।",
        "Tenglish": "Ippudu naaku chala prashnalu vastunnayi. Dayachesi konchem sepu tarvata malli prayatninchandi.",
        "Hinglish": "Abhi mujhe bahut saare sawaal mil rahe hain. Kripya thodi der baad phir se koshish karein.",
    },
    "unavailable": {
        "English": "Sorry, I'm having trouble answering right now. Please try again in a few minutes.",
        "Telugu": "క్షమించండి, ప్రస్తుతం సమాధానం ఇవ్వడంలో నాకు ఇబ్బంది ఉంది. దయచేసి కొన్ని నిమిషాల తర్వాత మళ్లీ ప్రయత్నించండి.",
        "Hindi": "क्षमा करें, मुझे अभी उत्तर देने में समस्या हो रही है। कृपया कुछ मिनट बाद फिर से प्रयास करें।",
        "Tenglish": "Kshaminchandi, ippudu samadhanam ivvadamlo naaku ibbandi undi. Dayachesi konni nimishala tarvata malli prayatninchandi.",
        "Hinglish": "Maaf kijiye, mujhe abhi jawab dene mein dikkat ho rahi hai. Kripya kuch minute baad phir se koshish karein.",
    },
    "invalid_response": {
        "English": "Sorry, I couldn't prepare a reliable answer this time. Please try rephrasing your question or try again.",
        "Telugu": "క్షమించండి, ఈసారి నేను నమ్మదగిన సమాధానం సిద్ధం చేయలేకపోయాను. దయచేసి మీ ప్రశ్నను మరో విధంగా అడగండి లేదా మళ్లీ ప్రయత్నించండి.",
        "Hindi": "क्षमा करें, इस बार मैं भरोसेमंद उत्तर तैयार नहीं कर सका। कृपया अपना प्रश्न दूसरे तरीके से पूछें या फिर से प्रयास करें।",
        "Tenglish": "Kshaminchandi, ee saari nenu nammadagina samadhanam siddham cheyaledu. Dayachesi mee prashnanu inko vidhanga adagandi leda malli prayatninchandi.",
        "Hinglish": "Maaf kijiye, is baar main bharosemand jawab taiyaar nahi kar paaya. Kripya apna sawaal dusre tarike se poochein ya phir se koshish karein.",
    },
    "quota": {
        "English": "Sorry, I've reached my daily limit for answering questions. Please try again tomorrow.",
        "Telugu": "క్షమించండి, ప్రశ్నలకు సమాధానం ఇచ్చే నా రోజువారీ పరిమితిని చేరుకున్నాను. దయచేసి రేపు మళ్లీ ప్రయత్నించండి.",
        "Hindi": "क्षमा करें, प्रश्नों का उत्तर देने की मेरी दैनिक सीमा पूरी हो गई है। कृपया कल फिर से प्रयास करें।",
        "Tenglish": "Kshaminchandi, prashnalaku samadhanam ichche naa rojuvari parimiti poorti ayyindi. Dayachesi repu malli prayatninchandi.",
        "Hinglish": "Maaf kijiye, sawaalon ke jawab dene ki meri daily limit poori ho gayi hai. Kripya kal phir se koshish karein.",
    },
    "rate_limited": {
        "English": "You're sending messages too quickly. Please wait a moment and try again.",
        "Telugu": "మీరు సందేశాలను చాలా వేగంగా పంపుతున్నారు. దయచేసి కొద్దిసేపు ఆగి మళ్లీ ప్రయత్నించండి.",
        "Hindi": "आप संदेश बहुत तेज़ी से भेज रहे हैं। कृपया थोड़ी देर रुककर फिर से प्रयास करें।",
        "Tenglish": "Meeru sandeshalu chala veganga pamputunnaru. Dayachesi konchem aagi malli prayatninchandi.",
        "Hinglish": "Aap messages bahut tezi se bhej rahe hain. Kripya thodi der ruk kar phir se koshish karein.",
    },
    "internal": {
        "English": "Sorry, something went wrong on our side. Please try again.",
        "Telugu": "క్షమించండి, మా వైపు ఏదో తప్పు జరిగింది. దయచేసి మళ్లీ ప్రయత్నించండి.",
        "Hindi": "क्षमा करें, हमारी ओर से कुछ गड़बड़ हो गई। कृपया फिर से प्रयास करें।",
        "Tenglish": "Kshaminchandi, maa vaipu edo thappu jarigindi. Dayachesi malli prayatninchandi.",
        "Hinglish": "Maaf kijiye, hamari taraf se kuch gadbad ho gayi. Kripya phir se koshish karein.",
    },
}


def too_long_message(limit: int, language: str = "English") -> str:
    """Friendly text for an over-long message; the limit is the only number in it."""
    texts = {
        "English": f"Your message is too long. Please keep it under {limit} characters.",
        "Telugu": f"మీ సందేశం చాలా పొడవుగా ఉంది. దయచేసి దానిని {limit} అక్షరాల లోపు ఉంచండి.",
        "Hindi": f"आपका संदेश बहुत लंबा है। कृपया इसे {limit} अक्षरों से कम रखें।",
        "Tenglish": f"Mee sandesham chala podavuga undi. Dayachesi daanini {limit} aksharala lopu unchandi.",
        "Hinglish": f"Aapka message bahut lamba hai. Kripya ise {limit} characters se kam rakhein.",
    }
    return texts.get(language, texts["English"])


def invalid_request_message(language: str = "English") -> str:
    texts = {
        "English": "Sorry, I couldn't read that request. Please check your message and try again.",
        "Telugu": "క్షమించండి, ఆ అభ్యర్థనను నేను చదవలేకపోయాను. దయచేసి మీ సందేశాన్ని పరిశీలించి మళ్లీ ప్రయత్నించండి.",
        "Hindi": "क्षमा करें, मैं वह अनुरोध पढ़ नहीं सका। कृपया अपना संदेश जाँचकर फिर से प्रयास करें।",
        "Tenglish": "Kshaminchandi, aa abhyarthananu nenu chadavaledu. Dayachesi mee sandeshanni parisheelinchi malli prayatninchandi.",
        "Hinglish": "Maaf kijiye, main wo request padh nahi paaya. Kripya apna message check karke phir se koshish karein.",
    }
    return texts.get(language, texts["English"])


def message_for(kind: str, language: str = "English") -> str:
    """Text for an error kind. Unknown/other languages fall back to English."""
    texts = MESSAGES[kind]
    return texts.get(language, texts["English"])
