"""
Data Models Module

This module contains Pydantic models for data validation and type safety.
"""

# Import only if modules exist (optional imports)
try:
    from .entities import *
except ImportError:
    pass

try:
    from .config import *
except ImportError:
    pass

# Annotation KG schema models
from .annotation_kg_schema import (
    AnnotationKGSchema,
    EntitySchema,
    RelationshipSchema,
    LLMConfig,
    EmbeddingConfig
)

__all__ = [
    'AnnotationKGSchema',
    'EntitySchema',
    'RelationshipSchema',
    'LLMConfig',
    'EmbeddingConfig'
]
