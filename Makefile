# ==============================================================================
# Makefile - Del-MaintOps Copilot (FITE IT Del)
# Mata Kuliah: 10S3001 Kecerdasan Buatan (+P) | Proyek Terpadu (Milestone 1 - 3)
# ==============================================================================

.PHONY: help sync test test-v run-cli run-app run-solver run-csp run-ga run-m2-benchmark build-index run-m3-benchmark run-chunking-exp clean

help:
	@echo ==============================================================================
	@echo  DEL-MAINTOPS COPILOT - AUTOMATION MENU (M1 - M3)
	@echo ==============================================================================
	@echo  make sync              - Sinkronisasi environment Python via Astral uv
	@echo  make test              - Jalankan seluruh unit test otomatis (pytest)
	@echo  make test-v            - Jalankan pytest dengan output verbose
	@echo  make run-cli           - Jalankan Copilot CLI Interaktif (M1 + M2 + M3)
	@echo  make run-app           - Jalankan Dashboard Web Gradio (M5)
	@echo  make run-solver        - Jalankan CSP & GA Solver pada 10 tiket resmi (M2)
	@echo  make run-m2-benchmark  - Jalankan Analisis Sensitivitas & Edge Cases (M2)
	@echo  make build-index       - Bangun indeks vektor ChromaDB persisten (M3)
	@echo  make run-m3-benchmark  - Jalankan Benchmark Hit@k, MRR & OOD Rejection (M3)
	@echo  make run-chunking-exp  - Jalankan Eksperimen Grid Parameter Chunking (M3)
	@echo  make clean             - Bersihkan cache Python (__pycache__, .pytest_cache)
	@echo ==============================================================================

sync:
	uv sync --extra dev

test:
	uv run pytest

test-v:
	uv run pytest -v

run-cli:
	uv run python src/interfaces/cli_app.py

run-app:
	uv run python app.py

run-solver:
	uv run python solver.py

run-csp:
	uv run python solver.py --algo csp

run-ga:
	uv run python solver.py --algo ga

run-m2-benchmark:
	uv run python scripts/run_m2_benchmark.py

build-index:
	uv run python scripts/build_index.py --reset

run-m3-benchmark:
	uv run python scripts/benchmark_retrieval.py

run-chunking-exp:
	uv run python scripts/chunking_experiment.py

clean:
	python -c "import shutil, glob; [shutil.rmtree(p, ignore_errors=True) for p in glob.glob('**/__pycache__', recursive=True) + ['.pytest_cache']]"
