
import json

from fastapi.testclient import TestClient

from app.main import app


def test_media_websocket_connection():
    client = TestClient(app)

    with client.websocket_connect("/media") as websocket:
        websocket.send_text(json.dumps({
            "event": "connected"
        }))

        websocket.send_text(json.dumps({
            "event": "start",
            "start": {
                "stream_sid": "test-stream-123"
            }
        }))

        websocket.send_text(json.dumps({
            "event": "stop"
        }))
