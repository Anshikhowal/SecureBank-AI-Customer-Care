import httpx
from .config import settings

async def connect_call(phone: str, call_id: str):
    required = [settings.exotel_account_sid, settings.exotel_api_key,
                settings.exotel_api_token, settings.exotel_caller_id,
                settings.public_base_url]
    if not all(required):
        raise RuntimeError("Configure Exotel credentials, caller ID and PUBLIC_BASE_URL")
    endpoint = f"{settings.exotel_base_url}/v1/Accounts/{settings.exotel_account_sid}/Calls/connect"
    ws_url = settings.public_base_url.replace("https://", "wss://").rstrip("/") + "/media"
    data = {
        "From": phone, "CallerId": settings.exotel_caller_id,
        "StreamUrl": ws_url, "StreamType": "bidirectional",
        "Record": "false", "CustomField": call_id,
        "StatusCallback": settings.public_base_url.rstrip("/") + "/webhooks/exotel/status",
        "StatusCallbackEvents[]": "terminal"
    }
    async with httpx.AsyncClient(timeout=30) as client:
        response = await client.post(endpoint, data=data,
            auth=(settings.exotel_api_key, settings.exotel_api_token))
        response.raise_for_status()
        return response.json()
