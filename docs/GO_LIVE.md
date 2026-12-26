# Go live: LLM + Email + WhatsApp (Zoho stays mock)

எல்லா கீஸையும் ப்ராஜெக்ட் ஃபோல்டர்ல இருக்கிற `.env` ஃபைல்ல மட்டும் தான் போடணும். இந்த ஃபைல் GitHub-க்கு போகாது. கீஸை சேட்லயோ, கோடுக்குள்ளயோ எங்கயும் ஒட்டாதீங்க.

ஒவ்வொரு பகுதியும் முடிஞ்சதும் இதை ஓட்டுங்க:
```
python -m scripts.check_connections
```

---

## 1. LLM (Groq, 5 நிமிஷம்)

1. https://console.groq.com/keys → **Create API Key** → கீயை காப்பி பண்ணுங்க.
2. `.env`-ல:
   ```
   GROQ_API_KEY=gsk_...
   GROQ_MODEL=openai/gpt-oss-120b
   ```
3. (விருப்பம்) Gemini ஃபால்பேக்: https://aistudio.google.com/apikey
   ```
   GOOGLE_API_KEY=...
   GEMINI_MODEL=gemini-3.8-flash
   ```
4. `python -m scripts.check_connections` ஓட்டினா `✅ Groq ... answered: 'ok'` வரணும்.

> மாடல் பேரு மாறியிருந்தா, அதாவது "model not found" வந்தா, console.groq.com/docs/models-ல இருக்கிற production மாடல் பேரை `GROQ_MODEL`-ல போடுங்க.

## 2. Email (Gmail, 10 நிமிஷம்)

1. https://myaccount.google.com/security → **2-Step Verification** ON பண்ணுங்க.
2. https://myaccount.google.com/apppasswords → பேரு "Collections Agent" → 16 எழுத்து **App Password** கிடைக்கும்.
3. `.env`-ல:
   ```
   EMAIL_MODE=live
   SMTP_USER=உங்க@gmail.com
   SMTP_PASSWORD=abcdefghijklmnop        # space இல்லாம 16 எழுத்து
   EMAIL_FROM=உங்க@gmail.com
   EMAIL_TEST_RECIPIENT=உங்க@gmail.com   # டெஸ்ட் பண்ணும்போது எல்லா மெயிலும் உங்களுக்கே வரும்
   ```
4. `python -m scripts.check_connections --send` ஓட்டுங்க. உங்க இன்பாக்ஸ்ல ஃபாரஸ்ட் கிரீன், கிரீம் கலர்ல பிராண்ட் பண்ணின ஒரு டெஸ்ட் மெயில் வரும்.

## 3. WhatsApp Cloud API (Meta, 20 நிமிஷம்)

1. https://developers.facebook.com → **My Apps → Create App** → type **Business** → **WhatsApp** product-ஐ சேர்க்கவும்.
2. **WhatsApp → API Setup** பக்கத்துல:
   - **Temporary access token** → காப்பி பண்ணுங்க. இது 24 மணி நேரம் தான் வேலை செய்யும்.
   - **Phone number ID** → காப்பி பண்ணுங்க. இது test number-னோட ID, போன் நம்பர் இல்ல.
   - **To** பகுதியில உங்க WhatsApp நம்பரை சேர்த்து, OTP வச்சு verify பண்ணுங்க. இது முக்கியம்: test number verify ஆன நம்பர்களுக்கு மட்டும் தான் அனுப்பும்.
3. `.env`-ல:
   ```
   WHATSAPP_MODE=live
   WHATSAPP_TOKEN=EAAG...
   WHATSAPP_PHONE_NUMBER_ID=1234567890
   WHATSAPP_TEST_RECIPIENT=+973XXXXXXXX   # உங்க நம்பர்
   WHATSAPP_VERIFY_TOKEN=ஏதாவது-ரகசிய-வார்த்தை
   ```
4. **24 மணி நேர விதி:** உங்க போன்லயிருந்து test business number-க்கு "hi"னு ஒரு மெசேஜ் அனுப்புங்க. அப்போ தான் அடுத்த 24 மணி நேரம் நம்ம ஏஜென்ட் சாதாரண மெசேஜ் அனுப்ப முடியும். அப்படி அனுப்பலன்னா `hello_world` template மட்டும் தான் வரும்.
5. `python -m scripts.check_connections --send` ஓட்டினா உங்க WhatsApp-ல டெஸ்ட் மெசேஜ் வரும்.

### ரிப்ளை வாங்க (webhook)

கஸ்டமர் ரிப்ளை பண்ணினா Meta அதை நம்ம API-க்கு அனுப்பும். லோக்கல்ல ஓட்டும்போது ஒரு பப்ளிக் URL தேவை:

```
uvicorn app.api.main:app --port 8000
cloudflared tunnel --url http://localhost:8000      # https://xxxx.trycloudflare.com மாதிரி ஒரு URL தரும்
```
(cloudflared டவுன்லோட்: https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/downloads/)

Meta → **WhatsApp → Configuration → Webhook**:
- Callback URL: `https://xxxx.trycloudflare.com/webhooks/whatsapp`
- Verify token: `.env`-ல நீங்க போட்ட `WHATSAPP_VERIFY_TOKEN`
- **Verify and save** அழுத்திட்டு, **messages** field-ஐ **Subscribe** பண்ணுங்க.

இப்போ உங்க போன்லயிருந்து reply பண்ணினா, அது கடைசியா மெசேஜ் அனுப்பின கஸ்டமரோட ரிப்ளையா எடுத்துக்கப்படும். உதாரணமா "نطلب تقسيط المبلغ على 3 أشهر" அனுப்பினா, ஏஜென்ட் 3 தவணை பிளான் போட்டு அப்ரூவலுக்கு அனுப்பும்.

### நிரந்தர token (24 மணி நேரம் தாண்டியும் வேலை செய்ய)

Meta Business Settings → **System users** → Add → Admin → **Generate token** → உங்க app-ஐ தேர்ந்தெடுங்க → permissions: `whatsapp_business_messaging`, `whatsapp_business_management` → இந்த token-ஐ `WHATSAPP_TOKEN`-ல போடுங்க.

---

## Safety rules built in

- Live mode-ல `WHATSAPP_TEST_RECIPIENT` / `EMAIL_TEST_RECIPIENT` செட் பண்ணியிருந்தா, எல்லா மெசேஜும் உங்களுக்கே வரும். அதுல `[to: +9733600xxxx]`னு எந்த கஸ்டமருக்குப் போக வேண்டியதுன்னு காட்டும்.
- அந்த ரெண்டும் செட் பண்ணாம இருந்தா, `ENVIRONMENT=prod` இல்லாத வரைக்கும் சிஸ்டம் அனுப்பவே அனுப்பாது. அதனால demo-ல இருக்கிற பொய் நம்பர்களுக்கு தவறுதலா மெசேஜ் போகாது.
- Pre-legal நோட்டீஸ், பெரிய தொகை, பேமென்ட் பிளான், டிஸ்ப்யூட், இதெல்லாம் எப்பவும் அப்ரூவலுக்கு தான் போகும்.

## Run it

```
uvicorn app.api.main:app      # அப்புறம் http://localhost:8000
```
சைட்பார்ல **Integrations** பகுதியில WhatsApp, Email, LLM மூணும் பச்சை **live** பில்லா காட்டணும்.
