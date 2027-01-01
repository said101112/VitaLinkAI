"""Local end-to-end test with synthetic data and a pinned self-signed certificate."""

import ssl
from pathlib import Path

import httpx

root = Path(__file__).resolve().parents[1] / ".local-secure"

# Test the actual browser-style cookie login separately from API-key clients.
with httpx.Client(
    base_url="https://localhost:8443/",
    verify=ssl.create_default_context(cafile=str(root / "localhost.crt")),
    timeout=150,
    trust_env=False,
    follow_redirects=False,
) as browser:
    assert browser.get("/").status_code == 302
    assert browser.get("/login").status_code == 200
    assert browser.get("/api/health").status_code == 401
    assert browser.get("/api/web-auth/check").status_code == 404
    origin = {"Origin": "https://localhost:8443"}
    assert browser.post("/auth/login", json={"username": "demo", "password": "invalid"},
                        headers=origin).status_code == 401
    protected = browser.post("/auth/login", json={"username": "demo",
        "password": (root / "api-key.txt").read_text().strip()}, headers=origin)
    assert protected.status_code == 204
    cookie_header = protected.headers["set-cookie"].lower()
    assert all(flag in cookie_header for flag in ("httponly", "secure", "samesite=strict"))
    assert browser.get("/").status_code == 200
    assert browser.get("/api/health").status_code == 200
    assert browser.post("/auth/logout", headers={"Origin": "null", "Sec-Fetch-Site": "cross-site"}).status_code == 403
    assert browser.post("/auth/logout", headers={"Origin": "null", "Sec-Fetch-Site": "same-origin"}).status_code == 303
    assert browser.get("/api/health").status_code == 401
    print("Web login, secure cookie and logout OK")
with httpx.Client(
    base_url="https://localhost:8443/api/",
    verify=ssl.create_default_context(cafile=str(root / "localhost.crt")),
    timeout=150,
    trust_env=False,
) as client:
    assert client.get("health").status_code == 401
    client.headers["X-API-Key"] = (root / "api-key.txt").read_text().strip()
    health = client.get("health").raise_for_status().json()
    assert health["status"] == "healthy" and health["ollama_model"] == "qwen2.5:7b"
    assert health["collection"] == "vitalink_hybrid_v2"
    assert client.get("voice/status").raise_for_status().json()["stt"]["available"]
    sid = (
        client.post("sessions", json={"preferred_language": "FR"})
        .raise_for_status()
        .json()["session_id"]
    )
    try:

        def turn(text):
            return (
                client.post(f"sessions/{sid}/messages", json={"content": text})
                .raise_for_status()
                .json()
            )

        first = turn("Une personne saigne beaucoup au niveau du bras après une chute.")
        assert (
            first["step_number"] == 1
            and first["document"]["scenario"] == "EXTERNAL_BLEEDING"
        )
        check = turn("fait")
        assert check["requires_answer"]
        wav = (
            client.post(
                "voice/synthesize",
                json={"language": "FR", "text": check["assistant_message"]},
            )
            .raise_for_status()
            .content
        )
        assert wav.startswith(b"RIFF")
        transcript = (
            client.post(
                "voice/transcribe",
                data={"language": "FR"},
                files={"audio": ("test.wav", wav, "audio/wav")},
            )
            .raise_for_status()
            .json()
        )
        assert transcript["text"].strip()
        assert turn("Non")["source_type"] == "FALLBACK"
        print(
            "TLS, auth, Ollama, retrieval, conditional guidance and synthetic voice round trip OK"
        )
    finally:
        client.delete(f"sessions/{sid}")
