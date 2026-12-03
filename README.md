# SecureBank AI Customer Care Voice Agent

A fictional-bank assessment prototype. It provides:
- Inbound FAQ simulation in English and Hindi
- Outbound call trigger with explicit consent check
- Duplicate-call prevention
- CSV campaign endpoint
- SQLite customer, call and message records
- Dashboard and call logs
- Optional Gemini responses and Exotel Connect Voice AI outbound API
- Bounded outbound concurrency

## Run on Windows
```powershell
py -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
uvicorn app.main:app --reload
```
Open http://127.0.0.1:8000 and API docs at http://127.0.0.1:8000/docs.

## Test inbound
```powershell
Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:8000/inbound/simulate?phone=%2B919800000099&message=How%20can%20I%20block%20my%20debit%20card"
```

## Optional Gemini
Set `AI_MODE=live` and `GEMINI_API_KEY` in `.env`. Gemini is used for questions not answered by the approved demo FAQ. Verify model availability and quota in Google AI Studio.

## Optional Exotel outbound
Set Exotel credentials, caller ID, `PUBLIC_BASE_URL`, and `EXOTEL_ENABLED=true`. Exotel's Connect Voice AI endpoint is:
`POST https://api.in.exotel.com/v1/Accounts/{AccountSid}/Calls/connect`
with Basic Auth (API key/token) and `From`, `CallerId`, `StreamUrl`, `StreamType=bidirectional`.
This feature must be enabled on the Exotel account and may incur charges. Use a public WSS endpoint. Test only with a consenting number.

## Live inbound / live audio limitation
`/media` accepts Exotel WebSocket lifecycle and media events but does not yet transcribe and synthesize live PCM audio. The production audio-turn adapter must buffer caller PCM, detect end-of-utterance, send correctly formatted audio to Sarvam STT, pass text to the AI, synthesize 8 kHz linear16 PCM with Sarvam TTS, and send Base64 PCM media events back to Exotel. Validate the exact Sarvam model, speaker and codec settings against your account before enabling real calls. Inbound number routing must be configured in Exotel to this Voicebot endpoint.

## Security and assessment notes
All bank data is fictional. This is not connected to real accounts or transactions. Never collect OTP, PIN, CVV, passwords or full card numbers. Outbound calls require consent. This prototype is not production-ready for 10,000 campaigns or 1,000 concurrent live calls. For production, add durable queueing, PostgreSQL, multiple workers, webhook authentication, opt-out handling, rate limits, retention controls and monitoring. Use load tests against a staging system, not real customers.
