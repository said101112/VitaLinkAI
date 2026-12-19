INTEGRATION_API_BASE_URL ?= http://localhost:8080/api

.PHONY: help config up up-native down ps logs build test test-backend test-frontend test-live check init-qdrant ingest shell provision-model provision-small-model download-voices bench-voice bench-voice-e2e

help:
	@echo "Emergency Assistant - Sprint 1"
	@echo ""
	@echo "  make config             Validate docker-compose.yml"
	@echo "  make up                 Build and start the full stack (http://localhost:8080)"
	@echo "  make up-native          Use an Ollama server already running on the host"
	@echo "  make down               Stop the stack"
	@echo "  make ps                 Show container status"
	@echo "  make logs               Follow backend logs"
	@echo "  make test               Run backend and frontend tests"
	@echo "  make test-live          Run live integration tests (INTEGRATION_API_BASE_URL required)"
	@echo "  make check              Run environment diagnostics"
	@echo "  make init-qdrant        Initialize the Qdrant collection"
	@echo "  make ingest             Validate and ingest the demo corpus"
	@echo "  make provision-model    Pull the configured Ollama model (separate step)"
	@echo "  make provision-small-model Pull the smaller fallback model"
	@echo "  make download-voices    Download the local Piper TTS voices (FR, AR) into ./voices"
	@echo "  make bench-voice        Measure local STT/TTS latency on fictitious samples"
	@echo "  make bench-voice-e2e    Voice -> text -> demo answer -> audio through the running stack"

config:
	docker compose config

up:
	docker compose up --build -d

up-native:
	docker compose -f docker-compose.yml -f docker-compose.native-ollama.yml up --build -d

down:
	docker compose down

ps:
	docker compose ps

logs:
	docker compose logs -f backend

build:
	docker compose build

test: test-backend test-frontend

test-backend:
	cd backend && python -m pytest tests -q

test-frontend:
	cd frontend && npm test

test-live:
	INTEGRATION_API_BASE_URL=$(INTEGRATION_API_BASE_URL) python -m pytest backend/tests/test_live_integration.py -m integration -q

check:
	python scripts/check_environment.py

init-qdrant:
	docker compose exec backend python scripts/initialize_qdrant.py

ingest:
	docker compose exec backend python scripts/ingest_corpus.py

shell:
	docker compose exec backend python -c "print('backend shell: use docker compose exec backend bash')"

provision-model:
	docker compose exec ollama ollama pull qwen2.5:14b

provision-small-model:
	docker compose exec ollama ollama pull qwen2.5:3b

download-voices:
	python -m piper.download_voices --data-dir voices fr_FR-siwis-medium ar_JO-kareem-medium

bench-voice:
	python scripts/benchmark_voice.py --whisper-models tiny,base,small --tts-provider $${VOICE_TTS_PROVIDER:-espeak} --output docs/voice_benchmark.json

bench-voice-e2e:
	python scripts/benchmark_voice.py --e2e-only --api-url $(INTEGRATION_API_BASE_URL)
