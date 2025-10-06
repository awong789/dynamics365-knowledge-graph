"""Basic tests to verify the test framework is working."""
import pytest


def test_import_main_package():
    """Test that the main package can be imported."""
    import src
    assert src is not None


def test_import_extractors():
    """Test that extractor modules can be imported."""
    from src.extractors import base
    assert base is not None


def test_import_loaders():
    """Test that loader modules can be imported."""
    from src.loaders import neo4j_connection
    assert neo4j_connection is not None


def test_import_transformers():
    """Test that transformer modules can be imported."""
    from src.transformers import graph_transformer
    assert graph_transformer is not None


def test_import_utils():
    """Test that utility modules can be imported."""
    from src.utils import file_manager
    assert file_manager is not None


def test_python_version():
    """Test that Python version is 3.10 or higher."""
    import sys
    assert sys.version_info >= (3, 10), "Python 3.10+ is required"
