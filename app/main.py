import asyncio, csv, io, json, uuid
from fastapi import FastAPI, HTTPException, UploadFile, File, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field
from .config import settings
from .database import db, init_db, now_iso
from .ai import get_reply
from .exotel import connect_call
from .voice import process_voice_turn
import tempfile
import wave
import base64
import os
import struct
import numpy as np
from .database import create_call, save_message, end_call

app = FastAPI(title=settings.app_name)
limit = asyncio.Semaphore(settings.max_concurrent_calls)

class Customer(BaseModel):
    name: str
    phone: str = Field(pattern=r'^\+[1-9]\d{7,14}$')
    preferred_language: str = "en-IN"
    consent_outbound: bool = False
    card_expiry: str | None = None
    kyc_status: str = "pending"

class Chat(BaseModel):
    call_id: str
    message: str
    language: str = "en-IN"

class Outbound(BaseModel):
    customer_id: int
    purpose: str = "card_expiry"

def new_call(phone, direction, purpose, customer_id=None, status="in-progress"):
    cid = str(uuid.uuid4())
    with db() as c:
        c.execute("INSERT INTO calls(call_id,customer_id,phone,direction,purpose,status,started_at) VALUES(?,?,?,?,?,?,?)",
                  (cid,customer_id,phone,direction,purpose,status,now_iso()))
    return cid

@app.on_event("startup")
def startup():
    init_db()
    with db() as c:
        if c.execute("SELECT COUNT(*) FROM customers").fetchone()[0] == 0:
            names = ["Aarav Sharma", "Ananya Verma", "Rahul Gupta", "Priya Singh", "Kabir Mehta",
                     "Ishita Rao", "Arjun Patel", "Meera Nair", "Vivaan Shah", "Diya Kapoor",
                     "Aditya Joshi", "Saanvi Iyer", "Reyansh Das", "Aadhya Menon", "Krish Malhotra",
                     "Anika Reddy", "Dev Khanna", "Myra Bose", "Rohan Kulkarni", "Kiara Sethi",
                     "Samar Jain", "Tara Mukherjee", "Neil Thomas", "Avni Bhat", "Yash Chawla"]
            # Reserved-looking invalid demo numbers; outbound consent is false by default.
            seed = [(name, f"+910000000{idx:03d}", "hi-IN" if idx % 2 == 0 else "en-IN",
                     0, f"2027-{(idx % 12) + 1:02d}", "pending" if idx % 3 else "verified")
                    for idx, name in enumerate(names, start=1)]
            c.executemany("INSERT INTO customers(name,phone,preferred_language,consent_outbound,card_expiry,kyc_status,created_at) VALUES(?,?,?,?,?,?,?)",
                          [(*x,now_iso()) for x in seed])

@app.get("/", response_class=HTMLResponse)
def dashboard():
    return PAGE

@app.get("/health")
def health():
    return {"status":"ok","ai_mode":settings.ai_mode,"exotel_enabled":settings.exotel_enabled}

@app.get("/customers")
def customers():
    with db() as c:
        return [dict(x) for x in c.execute("SELECT * FROM customers ORDER BY id")]

@app.post("/customers")
def add_customer(x: Customer):
    try:
        with db() as c:
            cur = c.execute("INSERT INTO customers(name,phone,preferred_language,consent_outbound,card_expiry,kyc_status,created_at) VALUES(?,?,?,?,?,?,?)",
                (x.name,x.phone,x.preferred_language,int(x.consent_outbound),x.card_expiry,x.kyc_status,now_iso()))
        return {"customer_id":cur.lastrowid}
    except Exception:
        raise HTTPException(409,"Phone already exists or customer data is invalid")

@app.post("/outbound/start")
async def outbound(x: Outbound):
    with db() as c:
        customer = c.execute("SELECT * FROM customers WHERE id=?",(x.customer_id,)).fetchone()
        if not customer: raise HTTPException(404,"Customer not found")
        if not customer["consent_outbound"]: raise HTTPException(403,"Explicit outbound consent is required")
        duplicate = c.execute("SELECT call_id FROM calls WHERE customer_id=? AND purpose=? AND status NOT IN ('failed','busy','no-answer')",
                              (x.customer_id,x.purpose)).fetchone()
        if duplicate: raise HTTPException(409,f"Duplicate prevented: {duplicate['call_id']}")
    cid = new_call(customer["phone"],"outbound",x.purpose,x.customer_id,"queued")
    async with limit:
        try:
            result = await connect_call(customer["phone"],cid) if settings.exotel_enabled else {"Call":{"Status":"mock_queued"}}
            status = result.get("Call",{}).get("Status","queued")
            with db() as c: c.execute("UPDATE calls SET status=? WHERE call_id=?",(status,cid))
            return {"call_id":cid,"status":status,"provider_response":result}
        except Exception as e:
            with db() as c: c.execute("UPDATE calls SET status='failed',last_error=? WHERE call_id=?",(str(e)[:500],cid))
            return {"call_id":cid,"status":"failed","error":str(e)}

@app.post("/outbound/campaign")
async def campaign(file: UploadFile = File(...)):
    rows = list(csv.DictReader(io.StringIO((await file.read()).decode("utf-8-sig"))))
    results = []
    for row in rows:
        try:
            results.append(await outbound(Outbound(customer_id=int(row["customer_id"]),purpose=row.get("purpose") or "card_expiry")))
        except Exception as e:
            results.append({"customer_id":row.get("customer_id"),"status":"skipped","error":str(e)})
    return {"submitted":len(results),"results":results}

@app.post("/inbound/simulate")
def inbound_simulate(phone: str, message: str, language: str = "en-IN"):
    cid = new_call(phone,"inbound","customer_query")
    answer = get_reply(message,language)
    with db() as c:
        c.execute("INSERT INTO messages(call_id,role,content,created_at) VALUES(?,?,?,?)",(cid,"user",message,now_iso()))
        c.execute("INSERT INTO messages(call_id,role,content,created_at) VALUES(?,?,?,?)",(cid,"assistant",answer,now_iso()))
        c.execute("UPDATE calls SET status='completed',outcome='answered',transcript=?,ended_at=? WHERE call_id=?",
                  (f"Customer: {message}\nAssistant: {answer}",now_iso(),cid))
    return {"call_id":cid,"answer":answer,"mode":"simulation"}

@app.post("/chat")
def chat(x: Chat):
    with db() as c:
        call = c.execute("SELECT * FROM calls WHERE call_id=?",(x.call_id,)).fetchone()
        if not call: raise HTTPException(404,"Call not found")
        history = [dict(m) for m in c.execute("SELECT role,content FROM messages WHERE call_id=? ORDER BY id",(x.call_id,))]
    answer = get_reply(x.message,x.language,history)
    with db() as c:
        c.execute("INSERT INTO messages(call_id,role,content,created_at) VALUES(?,?,?,?)",(x.call_id,"user",x.message,now_iso()))
        c.execute("INSERT INTO messages(call_id,role,content,created_at) VALUES(?,?,?,?)",(x.call_id,"assistant",answer,now_iso()))
    return {"answer":answer}

@app.get("/calls")
def calls():
    with db() as c:
        return [dict(x) for x in c.execute("SELECT * FROM calls ORDER BY id DESC LIMIT 500")]

@app.get("/calls/{call_id}")
def call_detail(call_id: str):
    with db() as c:
        call = c.execute("SELECT * FROM calls WHERE call_id=?",(call_id,)).fetchone()
        if not call: raise HTTPException(404,"Call not found")
        messages = [dict(x) for x in c.execute("SELECT * FROM messages WHERE call_id=? ORDER BY id",(call_id,))]
    return {"call":dict(call),"messages":messages}

@app.post("/webhooks/exotel/status")
async def exotel_status(payload: dict):
    cid = payload.get("CustomField")
    status = payload.get("Status") or payload.get("Call",{}).get("Status") or "unknown"
    if cid:
        with db() as c: c.execute("UPDATE calls SET status=?,ended_at=? WHERE call_id=?",(status,now_iso(),cid))
    return {"received":True,"status":status}

def save_audio_as_wav(audio_data: bytes) -> str:
    """Save Exotel 8 kHz PCM audio as a WAV file."""

    temp_file = tempfile.NamedTemporaryFile(
        suffix=".wav",
        delete=False
    )

    temp_file.close()

    with wave.open(temp_file.name, "wb") as wav_file:
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(8000)
        wav_file.writeframes(audio_data)

    return temp_file.name


async def handle_customer_audio(audio_data: bytes, history=None):
    """Process one customer speech turn and maintain conversation history."""

    if not audio_data:
        return None

    audio_path = save_audio_as_wav(audio_data)

    try:
        result = await process_voice_turn(
            audio_path,
            history=history
        )

        # Save this conversation turn for future context.
        if result and history is not None:
            if result.get("transcript") and result.get("response"):
                history.append({
                    "role": "user",
                    "content": result["transcript"]
                })

                history.append({
                    "role": "assistant",
                    "content": result["response"]
                })

                # Keep only the latest 10 messages.
                del history[:-10]

        return result

    except Exception as error:
        print(f"Voice processing error: {error}")
        return None

    finally:
        if os.path.exists(audio_path):
            os.remove(audio_path)


def is_silence(audio_data: bytes, threshold: int = 500) -> bool:
    """Check whether an incoming PCM audio chunk is mostly silent."""

    if not audio_data:
        return True

    samples = np.frombuffer(audio_data, dtype="<i2")

    if len(samples) == 0:
        return True

    rms = np.sqrt(np.mean(samples.astype(np.float64) ** 2))

    return rms < threshold


@app.websocket("/media")
async def media(ws: WebSocket):
    await ws.accept()

    stream_sid = None
    audio_buffer = bytearray()
    silence_chunks = 0
    speech_started = False
    conversation_history = []
    session_id = str(uuid.uuid4())
    print(f"New SecureBank session started: {session_id}")
    try:
        create_call(
            call_id=session_id,
            phone="unavailable",
            direction="inbound"
        )
        print("Call session saved in SQLite database")

    except Exception as error:
        print(f"Database call creation error: {error}")

    # Incoming audio chunks are approximately 100 ms.
    SILENCE_LIMIT = 8
    SILENCE_BYTES = 12800

    try:
        while True:
            message = await ws.receive_text()
            event = json.loads(message)
            event_type = event.get("event")

            if event_type == "connected":
                print("Exotel WebSocket connected")

            elif event_type == "start":
                stream_sid = event.get("stream_sid")
                if not stream_sid:
                    stream_sid = event.get("start", {}).get("stream_sid")
                print("Audio stream started:", stream_sid)

            elif event_type == "media":
                payload = event.get("media", {}).get("payload")

                if not payload:
                    continue

                chunk = base64.b64decode(payload)

                if is_silence(chunk):
                    if speech_started:
                        silence_chunks += 1
                        audio_buffer.extend(chunk)
                else:
                    speech_started = True
                    silence_chunks = 0
                    audio_buffer.extend(chunk)

                # Process after approximately 800 ms of silence.
                if speech_started and silence_chunks >= SILENCE_LIMIT:
                    customer_audio = bytes(audio_buffer[:-SILENCE_BYTES])

                    audio_buffer.clear()
                    silence_chunks = 0
                    speech_started = False

                    if customer_audio:
                        result = await handle_customer_audio(
                            customer_audio,
                            history=conversation_history
                        )
                        if result:
                            try:
                                if result.get("transcript"):
                                    save_message(
                                        session_id,
                                        "user",
                                        result["transcript"]
                                    )

                                if result.get("response"):
                                    save_message(
                                        session_id,
                                        "assistant",
                                        result["response"]
                                        )

                                print("Conversation messages saved in SQLite")

                            except Exception as error:
                                print(f"Database message saving error: {error}")

                        if result and result.get("audio") and stream_sid:
                            response_audio = result["audio"]

                            # Send audio in 3200-byte packets.
                            packet_size = 3200

                            for index in range(0, len(response_audio), packet_size):
                                packet = response_audio[index:index + packet_size]

                                if len(packet) < packet_size:
                                    packet += b"\x00" * (packet_size - len(packet))

                                await ws.send_text(json.dumps({
                                    "event": "media",
                                    "stream_sid": stream_sid,
                                    "media": {
                                        "payload": base64.b64encode(packet).decode("ascii")
                                    }
                                }))

                            await ws.send_text(json.dumps({
                                "event": "mark",
                                "stream_sid": stream_sid,
                                "mark": {"name": "response-complete"}
                            }))

            elif event_type == "stop":
                try:
                    end_call(session_id, status="completed")
                    print("Call completion saved in SQLite")
                except Exception as error:
                    print(f"Database call completion error: {error}")

                print(f"SecureBank session ended: {session_id}")
                print("Exotel audio stream stopped")
                break

    except WebSocketDisconnect:
        try:
            end_call(session_id, status="disconnected")
            print("Disconnected call saved in SQLite")
        except Exception as error:
            print(f"Database disconnect error: {error}")

        print(f"SecureBank session disconnected: {session_id}")
        print("Exotel WebSocket disconnected")

    except Exception as error:
        print(f"WebSocket error: {error}")


PAGE = '''
<!doctype html><html><head><meta charset="utf-8"><title>SecureBank Voice Agent</title>
<style>body{font:15px Arial;background:#f3f6fb;color:#17243a;margin:0}header{background:#10264a;color:white;padding:22px 5%}main{max-width:1100px;margin:24px auto;padding:0 16px}.box{background:white;padding:18px;border-radius:12px;margin:14px 0;box-shadow:0 2px 10px #0001}button{background:#1559bd;color:white;border:0;padding:9px 14px;border-radius:6px;cursor:pointer}input,select{padding:9px;margin:5px;border:1px solid #ccd4e0;border-radius:5px}table{width:100%;border-collapse:collapse}td,th{text-align:left;padding:9px;border-bottom:1px solid #eee}</style></head>
<body><header><h1>SecureBank AI Customer Care</h1><p>Inbound and outbound demo dashboard · Fictional data only</p></header><main>
<div class="box"><h3>Simulate inbound customer call</h3><input id="phone" value="+919800000099"><select id="lang"><option value="en-IN">English</option><option value="hi-IN">Hindi</option></select><input id="q" value="How can I block my debit card?" size="38"><button onclick="sim()">Ask AI</button><p id="answer"></p></div>
<div class="box"><h3>Customers and outbound consent</h3><div id="customers"></div></div>
<div class="box"><h3>Call history</h3><button onclick="load()">Refresh</button><div id="calls"></div></div></main>
<script>
async function load(){let [cs,cl]=await Promise.all([fetch('/customers').then(r=>r.json()),fetch('/calls').then(r=>r.json())]);
document.getElementById('customers').innerHTML='<table><tr><th>Name</th><th>Phone</th><th>Consent</th><th>Action</th></tr>'+cs.map(c=>`<tr><td>${c.name}</td><td>${c.phone}</td><td>${c.consent_outbound?'Yes':'No'}</td><td><button ${c.consent_outbound?'':'disabled'} onclick="dial(${c.id})">Call</button></td></tr>`).join('')+'</table>';
document.getElementById('calls').innerHTML='<table><tr><th>Call ID</th><th>Phone</th><th>Direction</th><th>Purpose</th><th>Status</th></tr>'+cl.map(c=>`<tr><td>${c.call_id.slice(0,8)}</td><td>${c.phone}</td><td>${c.direction}</td><td>${c.purpose}</td><td>${c.status}</td></tr>`).join('')+'</table>'}
async function sim(){let p=new URLSearchParams({phone:phone.value,message:q.value,language:lang.value});let r=await fetch('/inbound/simulate?'+p,{method:'POST'});let j=await r.json();answer.textContent=j.answer||j.detail;load()}
async function dial(id){let r=await fetch('/outbound/start',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({customer_id:id,purpose:'card_expiry'})});alert(JSON.stringify(await r.json()));load()}load();
</script></body></html>
'''
