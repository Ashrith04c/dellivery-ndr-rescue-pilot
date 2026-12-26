def opening(reason, lang):
    i = {"hi": 1, "hinglish": 2, "ta": 3}.get(lang, 0)
    return {
        "ADDRESS_ISSUE": "We couldn't locate you. Please send house number and street, landmark, PIN.|मकान नंबर और गली, पास की निशानी और पिन भेजें।|House number aur street, landmark aur PIN bhejein.|வீட்டு எண், தெரு, அடையாளம் மற்றும் அஞ்சல் குறியீட்டை அனுப்பவும்.",
        "CUSTOMER_REFUSED": "Do you still want delivery or should we return the parcel?|डिलीवरी चाहिए या वापस भेजें?|Delivery chahiye ya wapas bhejein?|பார்சல் வேண்டுமா அல்லது திருப்பி அனுப்பவா?",
        "COD_NOT_READY": "Would you like a secure online payment link or another delivery slot?|ऑनलाइन भुगतान लिंक या दूसरा समय चाहिए?|Online payment link ya doosra slot chahiye?|ஆன்லைன் கட்டண இணைப்பு அல்லது வேறு நேரம் வேண்டுமா?",
        "FUTURE_DELIVERY_REQUESTED": "Which day and slot would suit you for redelivery?|दोबारा डिलीवरी कब करें?|Dobara kab bhejein?|எந்த நாள் மற்றும் நேரம் வசதியாக இருக்கும்?",
    }.get(
        reason,
        "We missed you. What day and time can we try again?|आपसे संपर्क नहीं हुआ। किस दिन और समय भेजें?|Aapse baat nahi hui. Kab bhejein?|உங்களை தொடர்பு கொள்ள முடியவில்லை. மீண்டும் எப்போது அனுப்பலாம்?",
    ).split("|")[i]
