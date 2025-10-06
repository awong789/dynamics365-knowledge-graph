# Makefile for D365 Knowledge Graph Construction Project

.PHONY: help install dev-install test lint format clean run init validate

# Variables
PYTHON := python
PIP := pip
PROJECT_NAME := d365-kg-construct
VENV := venv

# Default target
help:
	@echo "Available commands:"
	@echo "  make install      - Install production dependencies"
	@echo "  make dev-install  - Install development dependencies"
	@echo "  make test        - Run tests"
	@echo "  make lint        - Run linting checks"
	@echo "  make format      - Format code with black"
	@echo "  make clean       - Clean up generated files"
	@echo "  make run         - Run the ETL pipeline"
	@echo "  make init        - Initialize Neo4j schema"
	@echo "  make validate    - Validate the knowledge graph"
	@echo "  make venv        - Create virtual environment"

# Create virtual environment
venv:
	$(PYTHON) -m venv $(VENV)
	@echo "Virtual environment created. Activate with:"
	@echo "  Windows: $(VENV)\\Scripts\\activate"
	@echo "  Unix/MacOS: source $(VENV)/bin/activate"

# Install production dependencies
install:
	$(PIP) install --upgrade pip
	$(PIP) install -r requirements.txt

# Install development dependencies
dev-install: install
	$(PIP) install -e .[dev]
	pre-commit install

# Run tests
test:
	pytest tests/ -v --cov=src --cov-report=html --cov-report=term

# Run specific test file
test-file:
	@read -p "Enter test file path: " filepath; \
	pytest $$filepath -v

# Run linting
lint:
	flake8 src/ tests/
	mypy src/
	black --check src/ tests/

# Format code
format:
	black src/ tests/
	isort src/ tests/

# Clean up generated files
clean:
	find . -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true
	find . -type f -name "*.pyc" -delete
	find . -type f -name "*.pyo" -delete
	find . -type f -name "*.pyd" -delete
	find . -type f -name ".coverage" -delete
	find . -type d -name "*.egg-info" -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name ".pytest_cache" -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name ".mypy_cache" -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name "htmlcov" -exec rm -rf {} + 2>/dev/null || true
	rm -rf build/ dist/ 2>/dev/null || true

# Run the ETL pipeline
run:
	$(PYTHON) -m src.cli run --mode=incremental

# Run full ETL pipeline
run-full:
	$(PYTHON) -m src.cli run --mode=full

# Initialize Neo4j schema
init:
	$(PYTHON) -m src.cli init

# Validate knowledge graph
validate:
	$(PYTHON) -m src.cli validate

# Check pipeline status
status:
	$(PYTHON) -m src.cli status

# Extract specific entity
extract:
	@read -p "Enter entity name (account/contact/lead/etc): " entity; \
	$(PYTHON) -m src.cli extract --entity=$$entity

# Docker commands
docker-build:
	docker build -t $(PROJECT_NAME) .

docker-run:
	docker run --env-file .env $(PROJECT_NAME)

docker-compose-up:
	docker-compose up -d

docker-compose-down:
	docker-compose down

# Documentation
docs:
	cd documents && sphinx-build -b html . _build/html

# Development server (if API is implemented)
serve:
	uvicorn src.api.main:app --reload --host 0.0.0.0 --port 8000

# Database backup
backup:
	@echo "Creating Neo4j backup..."
	@read -p "Enter backup name: " name; \
	neo4j-admin backup --database=neo4j --backup-dir=./backups --name=$$name

# Quick setup for new developers
setup: venv dev-install
	cp .env.example .env
	@echo "Setup complete! Next steps:"
	@echo "1. Activate virtual environment"
	@echo "2. Edit .env file with your credentials"
	@echo "3. Run 'make init' to initialize Neo4j"
	@echo "4. Run 'make run' to start the pipeline"
