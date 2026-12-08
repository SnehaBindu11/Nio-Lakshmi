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
    "internal": {
        "English": "Sorry, something went wrong on our side. Please try again.",
        "Telugu": "క్షమించండి, మా వైపు ఏదో తప్పు జరిగింది. దయచేసి మళ్లీ ప్రయత్నించండి.",
        "Hindi": "क्षमा करें, हमारी ओर से कुछ गड़बड़ हो गई। कृपया फिर से प्रयास करें।",
        "Tenglish": "Kshaminchandi, maa vaipu edo thappu jarigindi. Dayachesi malli prayatninchandi.",
        "Hinglish": "Maaf kijiye, hamari taraf se kuch gadbad ho gayi. Kripya phir se koshish karein.",
    },
}


def message_for(kind: str, language: str = "English") -> str:
    """Text for an error kind. Unknown/other languages fall back to English."""
    texts = MESSAGES[kind]
    return texts.get(language, texts["English"])
