"""
Utility Functions Module

This module contains helper functions and utilities.
"""

# Import connectivity utilities if available
try:
    from .connectivity import test_all_connectivity, test_neo4j_connectivity, test_d365_connectivity
    __all__ = ['test_all_connectivity', 'test_neo4j_connectivity', 'test_d365_connectivity']
except ImportError:
    __all__ = []
