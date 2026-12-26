# Odoo Community-ஐ கனெக்ட் பண்ணுறது

Odoo Community முழுசா ஃப்ரீ, ஓப்பன் சோர்ஸ். உங்க லேப்டாப்லயே Docker-ல ஓட்டலாம். நம்ம ஏஜென்ட் Odoo 19-ஓட **JSON-2 API** வழியா பேசுது (`/json/2/<model>/<method>` + API key). பழைய XML-RPC-ஐ Odoo நிறுத்தப் போகுது, அதனால அதை யூஸ் பண்ணல.

> இது ஒரு நிஜ Odoo 19 டேட்டாபேஸ்ல முழுசா டெஸ்ட் பண்ணினது: 20 partners, 50 invoices, 22 payments. எல்லா BHD தொகையும் ஒரு fils கூட மாறாம பொருந்துச்சு. Chatter notes, dispute notes, Register Payment மூணும் வேலை செய்யுது.

![Odoo invoice with agent notes](screenshots/06_odoo_chatter.png)

## 1. Odoo-வை ஓட்டுங்க (Docker Desktop தேவை)

```
docker compose --profile odoo up -d odoo
```
முதல் தடவை image டவுன்லோட் ஆக கொஞ்ச நேரம் ஆகும். அப்புறம் பிரவுசர்ல http://localhost:8069 திறங்க.

## 2. டேட்டாபேஸ் உருவாக்குங்க

http://localhost:8069 திறந்ததும் "Create Database" பக்கம் வரும். அதுல:
- **Master Password:** ஏதாவது ஒண்ணு போட்டு, அதை எழுதி வச்சுக்கோங்க.
- **Database Name:** `collections`
- **Email / Password:** உங்க admin லாகின்.
- **Language:** English
- **Country:** **Bahrain**. இதனால கரன்சி BHD-ஆ செட் ஆகும்.
- **Demo data:** டிக் பண்ண வேண்டாம்.

## 3. Invoicing app-ஐ இன்ஸ்டால் பண்ணுங்க

**Apps** மெனுவுக்குப் போய் **Invoicing**-ஐ தேடி **Activate** அழுத்துங்க.

## 4. API key எடுங்க

வலது மேல மூலையில இருக்கிற உங்க avatar-ஐ அழுத்தி **My Preferences → Account Security → New API Key** போங்க. பேரு "collections-agent"னு கொடுங்க. வர்ற கீயை காப்பி பண்ணிக்கோங்க, அது ஒரு தடவை மட்டும் தான் காட்டும்.

> "Account Security" டேப் தெரியலன்னா, Settings-ல கீழ வரைக்கும் ஸ்க்ரோல் பண்ணி **Activate the developer mode** அழுத்திட்டு மறுபடியும் பாருங்க.

## 5. `.env`-ல போடுங்க

```
ERP_BACKEND=odoo
ODOO_MODE=live
ODOO_URL=http://localhost:8069
ODOO_DB=collections
ODOO_API_KEY=இங்க-உங்க-கீ
```

செக் பண்ணுங்க:
```
python -m scripts.check_connections
```
`✅ Odoo  http://localhost:8069 reachable ...`னு வரணும்.

## 6. Demo டேட்டாவை Odoo-க்கு அனுப்புங்க (ஒரு தடவை மட்டும்)

```
python -m app.db.seed --reset
python -m scripts.odoo_seed
```
இது 20 கஸ்டமர், 50 இன்வாய்ஸ் உருவாக்கும், "VAT 10%" tax-உம் சேர்க்கும். ஏற்கனவே கட்டின இன்வாய்ஸ்களுக்கு payment பதிவு பண்ணும். அப்புறம் Odoo-ல **Invoicing → Customers → Invoices** போய் பாருங்க.

## 7. ஓட்டுங்க

```
uvicorn app.api.main:app      # அப்புறம் http://localhost:8000
```
சைட்பார்ல **Odoo: live** காட்டும். **Run collection cycle** அழுத்தினா:
- ஏஜென்ட்கள் Odoo-லிருந்து கட்டாத இன்வாய்ஸ்களை எடுக்கும்.
- அனுப்பின ஒவ்வொரு மெசேஜும் அந்த இன்வாய்ஸோட **chatter**-ல note-ஆ வரும்.
- கஸ்டமர் டிஸ்ப்யூட் பண்ணினா, ⚠️ note போடும்.
- டேஷ்போர்டு Conversations-ல ஒரு இன்வாய்ஸுக்கு "Mark paid" அழுத்தினா, Odoo-ஓட **Register Payment** வழியா payment பதிவு ஆகும். இன்வாய்ஸ் **Paid** ஆயிடும்.
- Odoo-லயே யாராவது payment போட்டா, அடுத்த sync-ல அந்த இன்வாய்ஸ் தானா queue-லிருந்து போயிடும்.

## இது எப்படி வேலை செய்யுது (இன்டர்வியூக்கு)

| செயல் | Odoo API call |
|---|---|
| கட்டாத இன்வாய்ஸ்கள் | `account.move/search_read`, domain: `move_type=out_invoice`, `state=posted`, `payment_state in (not_paid, partial)` |
| கஸ்டமர் விவரம் | `res.partner/read` (name, email, phone, lang, credit_limit, contacts) |
| Note / dispute | `account.move/message_post` (`subtype_xmlid=mail.mt_note`) |
| Payment | `account.payment.register/create` + `action_create_payments` (Odoo-வோட சொந்த wizard. அதனால journal, reconciliation எல்லாம் சரியா இருக்கும்) |

Odoo, Zoho ரெண்டும் **ஒரே MCP tool பேர்கள்** (`erp.list_overdue_invoices`, `erp.add_invoice_comment`, …) வச்சிருக்கு. அதனால `ERP_BACKEND`-ஐ மாத்தினா போதும், ஏஜென்ட் கோடுல எதையும் தொட வேண்டியதில்ல.
