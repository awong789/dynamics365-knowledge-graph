# Contributing to D365 Knowledge Graph Construction

We welcome contributions to the D365 Knowledge Graph Construction project! This document provides guidelines for contributing to the project.

## Table of Contents
- [Getting Started](#getting-started)
- [Development Process](#development-process)
- [Code Standards](#code-standards)
- [Testing Guidelines](#testing-guidelines)
- [Submitting Changes](#submitting-changes)
- [Community Guidelines](#community-guidelines)

## Getting Started

### Prerequisites
- Python 3.9 or higher
- Git
- Access to a Neo4j Aura database (for testing)
- Access to a Dynamics 365 environment (for testing)

### Setting Up Your Development Environment

1. **Fork the repository** on GitHub
2. **Clone your fork** locally:
   ```bash
   git clone https://github.com/your-username/D365KGConstruct.git
   cd D365KGConstruct
   ```

3. **Set up your development environment**:
   ```bash
   # Create virtual environment
   python -m venv venv

   # Activate virtual environment
   # On Windows:
   venv\Scripts\activate
   # On Linux/Mac:
   source venv/bin/activate

   # Install dependencies
   make dev-install
   ```

4. **Configure your environment**:
   ```bash
   cp .env.example .env
   # Edit .env with your test credentials
   ```

5. **Verify your setup**:
   ```bash
   python -m src.cli --help
   make lint
   pytest tests/ -v
   ```

## Development Process

### Branch Strategy
- **main**: Production-ready code
- **develop**: Integration branch for features
- **feature/**: Feature development branches
- **hotfix/**: Critical bug fixes

### Working on a Feature

1. **Create a feature branch**:
   ```bash
   git checkout -b feature/your-feature-name
   ```

2. **Make your changes** following the code standards below

3. **Test your changes**:
   ```bash
   make lint
   make format
   pytest tests/ -v --cov=src
   ```

4. **Commit your changes**:
   ```bash
   git add .
   git commit -m "feat: add your feature description"
   ```

5. **Push and create a Pull Request**

## Code Standards

### Python Code Style
- **PEP 8**: Follow Python Enhancement Proposal 8
- **Type Hints**: Use type hints for all function parameters and return values
- **Line Length**: Maximum 100 characters per line
- **Docstrings**: Use Google-style docstrings for all public functions and classes

### Code Formatting
We use automated code formatting tools:
```bash
# Format code
make format

# Check formatting
make lint
```

### Example Code Style
```python
from typing import Optional, List, Dict, Any
from pydantic import BaseModel


class DataExtractor:
    """Extract data from Dynamics 365 Dataverse.

    This class provides methods to extract entities from D365
    and save them to local storage.

    Args:
        client: The authenticated D365 client
        config: Configuration settings
    """

    def __init__(self, client: D365Client, config: Config) -> None:
        self.client = client
        self.config = config

    async def extract_entities(
        self,
        entity_type: str,
        batch_size: int = 1000
    ) -> List[Dict[str, Any]]:
        """Extract entities from D365.

        Args:
            entity_type: The type of entity to extract
            batch_size: Number of records per batch

        Returns:
            List of extracted entity records

        Raises:
            ExtractionError: When extraction fails
        """
        pass
```

### Naming Conventions
- **Classes**: PascalCase (`DataExtractor`)
- **Functions/Variables**: snake_case (`extract_entities`)
- **Constants**: UPPER_SNAKE_CASE (`MAX_BATCH_SIZE`)
- **Private methods**: Leading underscore (`_internal_method`)

## Testing Guidelines

### Test Structure
```
tests/
├── unit/                # Fast, isolated unit tests
├── integration/         # Integration tests with external services
└── fixtures/           # Test data and mock objects
```

### Writing Tests
- **Unit Tests**: Test individual functions/classes in isolation
- **Integration Tests**: Test component interactions
- **Test Coverage**: Aim for >90% code coverage
- **Test Naming**: Use descriptive test names

### Example Test
```python
import pytest
from unittest.mock import Mock, AsyncMock

class TestDataExtractor:
    """Test suite for DataExtractor class."""

    @pytest.fixture
    def mock_client(self):
        """Create a mock D365 client."""
        client = Mock()
        client.get_entities = AsyncMock(return_value=[{'id': '1'}])
        return client

    @pytest.fixture
    def extractor(self, mock_client):
        """Create DataExtractor instance with mock client."""
        config = Mock()
        return DataExtractor(mock_client, config)

    @pytest.mark.asyncio
    async def test_extract_entities_success(self, extractor, mock_client):
        """Test successful entity extraction."""
        # Arrange
        entity_type = "account"
        expected_result = [{'id': '1'}]

        # Act
        result = await extractor.extract_entities(entity_type)

        # Assert
        assert result == expected_result
        mock_client.get_entities.assert_called_once_with(entity_type)
```

### Running Tests
```bash
# Run all tests
pytest tests/ -v

# Run with coverage
pytest tests/ -v --cov=src --cov-report=html

# Run specific test file
pytest tests/unit/test_extractors.py -v

# Run tests matching pattern
pytest tests/ -k "test_extract" -v
```

## Submitting Changes

### Pull Request Process

1. **Ensure your code follows all standards** above
2. **Update documentation** if needed
3. **Add tests** for new functionality
4. **Update CHANGELOG.md** with your changes
5. **Create a detailed Pull Request** with:
   - Clear title and description
   - Link to related issues
   - Screenshots/demos if applicable
   - Testing instructions

### Pull Request Template
```markdown
## Description
Brief description of changes

## Type of Change
- [ ] Bug fix
- [ ] New feature
- [ ] Breaking change
- [ ] Documentation update

## Testing
- [ ] Unit tests pass
- [ ] Integration tests pass
- [ ] Manual testing completed

## Checklist
- [ ] Code follows style guidelines
- [ ] Self-review completed
- [ ] Documentation updated
- [ ] Tests added/updated
```

### Code Review Process
- All PRs require at least one review
- Address all review comments
- Maintain a respectful tone in discussions
- Be open to feedback and suggestions

## Community Guidelines

### Communication
- **Be Respectful**: Treat all community members with respect
- **Be Constructive**: Provide helpful feedback and suggestions
- **Be Patient**: Remember that contributors have different experience levels
- **Be Inclusive**: Welcome newcomers and help them get started

### Reporting Issues
When reporting bugs or requesting features:
1. **Search existing issues** first
2. **Use issue templates** when available
3. **Provide detailed information**:
   - Operating system and version
   - Python version
   - Error messages and stack traces
   - Steps to reproduce
   - Expected vs actual behavior

### Getting Help
- **GitHub Issues**: For bugs and feature requests
- **GitHub Discussions**: For questions and general discussion
- **Documentation**: Check the `documents/` folder first

## Development Commands Reference

```bash
# Environment setup
make venv                    # Create virtual environment
make dev-install            # Install development dependencies
make install                # Install production dependencies

# Code quality
make lint                   # Run linting (flake8 + mypy + black --check)
make format                 # Format code (black + isort)

# Testing
pytest tests/ -v --cov=src  # Run tests with coverage
make test                   # Run test suite

# Project operations
python -m src.cli --help    # View CLI help
make docker-build          # Build Docker image
make docker-compose-up     # Start services with docker-compose
```

## Recognition

Contributors are recognized in:
- **README.md**: Contributors section
- **CHANGELOG.md**: Release notes
- **GitHub**: Contributor insights

Thank you for contributing to D365 Knowledge Graph Construction! 🎉

## Questions?

If you have questions about contributing, please:
1. Check the [documentation](documents/)
2. Search [existing issues](https://github.com/your-org/D365KGConstruct/issues)
3. Create a new issue with the "question" label