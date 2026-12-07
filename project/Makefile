.PHONY: build up demo index mcp-pin mcp-schemas test-mcp down data db check
build:
	docker compose build
up:
	docker compose up -d milvus mcp
# With the supplied .env and reviewed shipped pins, one command indexes rules and runs the demo.
# Embedding/chat requests can incur costs under the configured budget.
demo: up
	docker compose run --rm app --prepare-index
index: up
	docker compose run --rm --entrypoint python app -m project.cli --index-only
# Explicit management operation only; trust state is written on the host.
mcp-pin: up
	PYTHONPATH=src .venv/bin/python -m project.mcp_client pin --accept
mcp-schemas:
	docker compose run --rm --entrypoint python app -m project.mcp_client schemas
test-mcp:
	.venv/bin/python -m pytest -q tests/test_mcp.py
down:
	docker compose down
data:
	uvx --python 3.13 --from kaggle==2.2.5 kaggle datasets download olistbr/brazilian-ecommerce -p data/raw/archive --unzip
db:
	uv run python scripts/init_db.py
check:
	uv run python -m pytest -q
	uv run python scripts/check_feedback.py
	uv run python scripts/evaluate_final.py --tasks data/eval/golden_set.jsonl
	uv run python scripts/audit_release.py
	git diff --check
	git diff --cached --check
