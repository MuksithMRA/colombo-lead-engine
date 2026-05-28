"""
Colombo WhatsApp Business Bot — Deploy on Railway
Built with FastAPI + WhatsApp Cloud API (Meta)
"""

import os
import json
import logging
from typing import Optional
from datetime import datetime

import httpx
from fastapi import FastAPI, Request, HTTPException, Form
from fastapi.responses import JSONResponse, HTMLResponse
from pydantic import BaseModel

# ─── Config ──────────────────────────────────────────────────────────────────

WHATSAPP_TOKEN = os.getenv("WHATSAPP_TOKEN", "")
VERIFY_TOKEN = os.getenv("VERIFY_TOKEN", "colombo_bot_123")
PHONE_NUMBER_ID = os.getenv("PHONE_NUMBER_ID", "")
APP_SECRET = os.getenv("APP_SECRET", "")

WHATSAPP_API = f"https://graph.facebook.com/v22.0/{PHONE_NUMBER_ID}/messages"

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("whatsapp-bot")

app = FastAPI(title="Colombo WhatsApp Business Bot")

# ─── In-memory store (replace with Railway Postgres in production) ──────────

conversations: dict = {}
business_hours_cache: dict = {}

# ─── Models ──────────────────────────────────────────────────────────────────

class WhatsAppMessage(BaseModel):
    object: str
    entry: list

# ─── Bot Logic ───────────────────────────────────────────────────────────────

BUSINESS_INFO = {
    "name": "Your Business Name",
    "hours": "Mon-Sat: 9 AM - 6 PM",
    "phone": "+94 XX XXX XXXX",
    "address": "Colombo, Sri Lanka",
    "services": [
        "AI Chatbots for WhatsApp",
        "Business Automation",
        "Flutter App Development",
        "AI Integration",
    ],
}

AUTO_REPLIES = {
    "hello": "👋 Hi! Welcome to {name}. How can I help you today?",
    "hi": "👋 Hello! Thanks for reaching out to {name}. What can we do for you?",
    "hours": "⏰ Our business hours are: {hours}",
    "address": "📍 We're located at: {address}",
    "services": "🔧 Our services:\n{services}",
    "price": "💰 Please share more details about what you need, and we'll provide a customized quote!",
    "contact": "📞 You can reach us at {phone} during business hours.",
    "default": "🤖 Thanks for your message! A team member will get back to you shortly.\n\nIn the meantime, you can:\n• Type 'hours' for business hours\n• Type 'services' to see what we offer\n• Type 'contact' for our phone number",
}

def get_auto_reply(text: str) -> str:
    """Generate an auto-reply based on incoming message."""
    text_lower = text.lower().strip()
    
    # Simple keyword matching
    if any(greeting in text_lower for greeting in ["hello", "hi", "hey", "good morning", "good evening"]):
        return AUTO_REPLIES["hello"].format(**BUSINESS_INFO)
    elif any(word in text_lower for word in ["hour", "open", "close", "time"]):
        return AUTO_REPLIES["hours"].format(**BUSINESS_INFO)
    elif any(word in text_lower for word in ["address", "location", "where"]):
        return AUTO_REPLIES["address"].format(**BUSINESS_INFO)
    elif any(word in text_lower for word in ["service", "what do you", "offer"]):
        svc = "\n".join(f"  • {s}" for s in BUSINESS_INFO["services"])
        return AUTO_REPLIES["services"].format(services=svc)
    elif any(word in text_lower for word in ["price", "cost", "rate", "how much", "fee"]):
        return AUTO_REPLIES["price"]
    elif any(word in text_lower for word in ["contact", "phone", "call", "number"]):
        return AUTO_REPLIES["contact"].format(**BUSINESS_INFO)
    else:
        return AUTO_REPLIES["default"]


async def send_whatsapp(to: str, message: str) -> bool:
    """Send a WhatsApp message via Cloud API."""
    if not WHATSAPP_TOKEN:
        log.warning("WHATSAPP_TOKEN not set — skipping send")
        return False
    
    headers = {
        "Authorization": f"Bearer {WHATSAPP_TOKEN}",
        "Content-Type": "application/json",
    }
    
    payload = {
        "messaging_product": "whatsapp",
        "to": to,
        "type": "text",
        "text": {"body": message},
    }
    
    try:
        async with httpx.AsyncClient() as client:
            r = await client.post(WHATSAPP_API, headers=headers, json=payload, timeout=15)
            log.info(f"Sent to {to}: {r.status_code}")
            return r.status_code == 200
    except Exception as e:
        log.error(f"Send failed: {e}")
        return False


# ─── Routes ──────────────────────────────────────────────────────────────────

@app.get("/")
async def root():
    return {"status": "ok", "name": "Colombo WhatsApp Bot", "version": "1.0"}

@app.get("/webhook")
async def verify_webhook(
    hub_mode: str = "hub.mode",
    hub_verify_token: str = "hub.verify_token",
    hub_challenge: str = "hub.challenge",
):
    """WhatsApp Cloud API webhook verification."""
    if hub_mode == "subscribe" and hub_verify_token == VERIFY_TOKEN:
        log.info("Webhook verified successfully!")
        return int(hub_challenge)
    raise HTTPException(status_code=403, detail="Verification failed")

@app.post("/webhook")
async def handle_webhook(body: dict):
    """Receive incoming WhatsApp messages."""
    log.info(f"Webhook received: {json.dumps(body, indent=2)[:500]}")
    
    try:
        entry = body["entry"][0]
        changes = entry["changes"][0]
        value = changes["value"]
        
        if "messages" in value:
            for msg in value["messages"]:
                from_number = msg["from"]
                msg_type = msg.get("type", "")
                
                if msg_type == "text":
                    text = msg["text"]["body"]
                    log.info(f"Message from {from_number}: {text}")
                    
                    # Get auto-reply
                    reply = get_auto_reply(text)
                    
                    # Send response
                    await send_whatsapp(from_number, reply)
                    
                    # Track conversation
                    conversations[from_number] = {
                        "last_message": text,
                        "last_reply": reply,
                        "timestamp": datetime.now().isoformat(),
                        "count": conversations.get(from_number, {}).get("count", 0) + 1,
                    }
    
    except Exception as e:
        log.error(f"Webhook processing error: {e}")
    
    return {"status": "ok"}


@app.post("/send")
async def send_message(to: str = Form(...), message: str = Form(...)):
    """Manually send a message (useful for your admin panel)."""
    success = await send_whatsapp(to, message)
    return {"success": success, "to": to}


@app.get("/conversations")
async def list_conversations():
    """View recent conversations (admin only)."""
    return {
        "total": len(conversations),
        "conversations": {
            k: v for k, v in sorted(
                conversations.items(),
                key=lambda x: x[1].get("timestamp", ""),
                reverse=True
            )[:20]
        }
    }


@app.get("/health")
async def health():
    return {
        "status": "healthy",
        "uptime": datetime.now().isoformat(),
        "conversations_today": len(conversations),
        "whatsapp_configured": bool(WHATSAPP_TOKEN),
        "phone_number_id": bool(PHONE_NUMBER_ID),
    }


# ─── Admin Dashboard ─────────────────────────────────────────────────────────

ADMIN_HTML = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>WhatsApp Bot Admin</title>
    <style>
        * { margin: 0; padding: 0; box-sizing: border-box; }
        body { font-family: system-ui, -apple-system, sans-serif; background: #0f172a; color: #e2e8f0; padding: 2rem; }
        .container { max-width: 800px; margin: 0 auto; }
        h1 { font-size: 1.8rem; margin-bottom: 0.5rem; background: linear-gradient(135deg, #25D366, #128C7E); -webkit-background-clip: text; -webkit-text-fill-color: transparent; }
        .subtitle { color: #94a3b8; margin-bottom: 2rem; }
        .card { background: #1e293b; border-radius: 12px; padding: 1.5rem; margin-bottom: 1rem; border: 1px solid #334155; }
        .card h2 { font-size: 1.1rem; margin-bottom: 1rem; color: #38bdf8; }
        input, textarea { width: 100%; padding: 0.75rem; border: 1px solid #334155; border-radius: 8px; background: #0f172a; color: #e2e8f0; font-size: 0.9rem; margin-bottom: 0.75rem; }
        button { background: #25D366; color: #000; border: none; padding: 0.75rem 1.5rem; border-radius: 8px; font-weight: 600; cursor: pointer; font-size: 0.9rem; }
        button:hover { background: #20bd5a; }
        .response { margin-top: 1rem; padding: 0.75rem; background: #0f172a; border-radius: 8px; font-family: monospace; font-size: 0.85rem; white-space: pre-wrap; }
        .status-dot { display: inline-block; width: 10px; height: 10px; border-radius: 50%; margin-right: 0.5rem; }
        .green { background: #22c55e; }
        .red { background: #ef4444; }
        label { display: block; margin-bottom: 0.25rem; color: #94a3b8; font-size: 0.85rem; }
    </style>
</head>
<body>
    <div class="container">
        <h1>WhatsApp Bot Admin</h1>
        <p class="subtitle">Your Colombo Business Automation Dashboard</p>

        <div class="card">
            <h2>📨 Send Message</h2>
            <form id="sendForm">
                <label>Phone Number (with country code, e.g. 9477XXXXXXX)</label>
                <input type="text" id="to" placeholder="9477XXXXXXX" required>
                <label>Message</label>
                <textarea id="message" rows="3" placeholder="Type your message here..." required></textarea>
                <button type="submit">Send via WhatsApp</button>
            </form>
            <div id="sendResult" class="response"></div>
        </div>

        <div class="card">
            <h2>📊 Health Status</h2>
            <button onclick="checkHealth()">Refresh Status</button>
            <div id="healthResult" class="response"></div>
        </div>

        <div class="card">
            <h2>💬 Recent Conversations</h2>
            <button onclick="loadConversations()">Load Conversations</button>
            <div id="convResult" class="response"></div>
        </div>
    </div>

    <script>
        document.getElementById('sendForm').addEventListener('submit', async (e) => {
            e.preventDefault();
            const to = document.getElementById('to').value;
            const message = document.getElementById('message').value;
            const result = document.getElementById('sendResult');
            result.textContent = 'Sending...';
            
            const formData = new FormData();
            formData.append('to', to);
            formData.append('message', message);
            
            const res = await fetch('/send', { method: 'POST', body: formData });
            const data = await res.json();
            result.textContent = JSON.stringify(data, null, 2);
        });

        async function checkHealth() {
            const result = document.getElementById('healthResult');
            const res = await fetch('/health');
            const data = await res.json();
            const status = data.whatsapp_configured ? '✅ Configured' : '❌ Not Configured';
            result.innerHTML = `
                Status: ${status}\\n
                Conversations today: ${data.conversations_today}\\n
                WhatsApp: ${data.whatsapp_configured ? '✅' : '❌'}\\n
                Phone ID: ${data.phone_number_id ? '✅' : '❌'}
            `;
        }

        async function loadConversations() {
            const result = document.getElementById('convResult');
            const res = await fetch('/conversations');
            const data = await res.json();
            result.textContent = JSON.stringify(data, null, 2);
        }
    </script>
</body>
</html>
"""

@app.get("/admin")
async def admin_panel():
    return HTMLResponse(ADMIN_HTML)


# ─── Run ─────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    import uvicorn
    port = int(os.getenv("PORT", "8000"))
    uvicorn.run(app, host="0.0.0.0", port=port)
