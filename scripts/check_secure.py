"""Local end-to-end test with synthetic data and a pinned self-signed certificate."""

import ssl
from pathlib import Path

import httpx

root = Path(__file__).resolve().parents[1] / ".local-secure"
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
