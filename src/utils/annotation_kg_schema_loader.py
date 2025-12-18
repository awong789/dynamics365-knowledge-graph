"""
Annotation KG Schema Loader

Utility for loading and validating the annotation KG extraction schema configuration.
"""

import os
import yaml
import re
from pathlib import Path
from typing import Dict, Any, Optional
from loguru import logger
from dotenv import load_dotenv

from src.models.annotation_kg_schema import (
    AnnotationKGSchema,
    EntitySchema,
    RelationshipSchema,
    LLMConfig,
    EmbeddingConfig
)


class AnnotationKGSchemaLoader:
    """
    Loads and validates annotation KG extraction schema configuration
    """

    def __init__(self, config_path: Optional[str] = None):
        """
        Initialize schema loader

        Args:
            config_path: Path to annotation_kg_schema.yaml (default: config/annotation_kg_schema.yaml)
        """
        self.config_path = config_path or "config/annotation_kg_schema.yaml"
        self.schema: Optional[AnnotationKGSchema] = None
        load_dotenv()

    def load_schema(self) -> AnnotationKGSchema:
        """
        Load and validate schema configuration

        Returns:
            Validated AnnotationKGSchema instance

        Raises:
            FileNotFoundError: If config file not found
            ValueError: If schema validation fails
        """
        logger.info(f"Loading annotation KG schema from: {self.config_path}")

        # Check if file exists
        config_file = Path(self.config_path)
        if not config_file.exists():
            raise FileNotFoundError(f"Schema configuration not found: {self.config_path}")

        # Read YAML file
        with open(config_file, 'r', encoding='utf-8') as f:
            content = f.read()

        # Substitute environment variables
        content = self._substitute_env_vars(content)

        # Parse YAML
        try:
            config_dict = yaml.safe_load(content)
        except yaml.YAMLError as e:
            raise ValueError(f"Failed to parse YAML: {e}")

        # Validate with Pydantic
        try:
            self.schema = AnnotationKGSchema(**config_dict)
            logger.success(f"✓ Schema loaded successfully: {self.schema.version}")
            logger.info(f"  - {len(self.schema.entities)} entity types defined")
            logger.info(f"  - {len(self.schema.relationships)} relationship types defined")
            logger.info(f"  - LLM provider: {self.schema.llm.provider}")
            logger.info(f"  - Embedding provider: {self.schema.embeddings.provider}")
            return self.schema

        except Exception as e:
            raise ValueError(f"Schema validation failed: {e}")

    def _substitute_env_vars(self, content: str) -> str:
        """
        Substitute environment variables in YAML content

        Args:
            content: YAML content with ${VAR:default} placeholders

        Returns:
            Content with environment variables substituted
        """
        def replace_env_var(match):
            var_name = match.group(1)
            default_value = match.group(2) if match.group(2) else ""
            value = os.getenv(var_name, default_value)
            # Remove quotes if default value had them
            if default_value.startswith('"') and default_value.endswith('"'):
                default_value = default_value[1:-1]
            return value or default_value

        # Pattern: ${VAR_NAME:default_value} or ${VAR_NAME}
        pattern = r'\$\{([^:}]+)(?::([^}]*))?\}'
        return re.sub(pattern, replace_env_var, content)

    def get_schema(self) -> AnnotationKGSchema:
        """
        Get loaded schema (loads if not already loaded)

        Returns:
            AnnotationKGSchema instance
        """
        if self.schema is None:
            self.schema = self.load_schema()
        return self.schema

    def get_entity_types(self) -> list[str]:
        """Get list of all entity type names"""
        schema = self.get_schema()
        return schema.get_entity_types_list()

    def get_relationship_types(self) -> list[str]:
        """Get list of all relationship type names"""
        schema = self.get_schema()
        return schema.get_relationship_types_list()

    def get_entity_schema(self, entity_type: str) -> Optional[EntitySchema]:
        """Get schema for specific entity type"""
        schema = self.get_schema()
        return schema.get_entity_schema(entity_type)

    def get_relationship_schema(self, relationship_type: str) -> Optional[RelationshipSchema]:
        """Get schema for specific relationship type"""
        schema = self.get_schema()
        return schema.get_relationship_schema(relationship_type)

    def get_linkable_entities(self) -> list[EntitySchema]:
        """Get entities that can be linked to D365"""
        schema = self.get_schema()
        return schema.get_linkable_entities()

    def validate_schema(self) -> Dict[str, Any]:
        """
        Validate schema configuration and return validation report

        Returns:
            Dictionary with validation results
        """
        schema = self.get_schema()
        validation_report = {
            "valid": True,
            "version": schema.version,
            "entity_count": len(schema.entities),
            "relationship_count": len(schema.relationships),
            "issues": [],
            "warnings": []
        }

        # Check for entity types referenced in relationships
        entity_types = set(schema.get_entity_types_list())

        for rel in schema.relationships:
            # Check from_entity
            from_entities = [rel.from_entity] if isinstance(rel.from_entity, str) else rel.from_entity
            for entity in from_entities:
                if entity != "*" and entity not in entity_types:
                    validation_report["issues"].append(
                        f"Relationship '{rel.type}' references unknown from_entity: {entity}"
                    )
                    validation_report["valid"] = False

            # Check to_entity
            to_entities = [rel.to_entity] if isinstance(rel.to_entity, str) else rel.to_entity
            for entity in to_entities:
                if entity != "*" and entity not in entity_types:
                    validation_report["issues"].append(
                        f"Relationship '{rel.type}' references unknown to_entity: {entity}"
                    )
                    validation_report["valid"] = False

        # Check Neo4j labels are defined for all entity types
        for entity_type in entity_types:
            neo4j_label = schema.get_neo4j_label(entity_type)
            if neo4j_label is None:
                validation_report["warnings"].append(
                    f"Entity type '{entity_type}' has no Neo4j label mapping"
                )

        # Check D365 entity linking configuration
        linkable_entities = schema.get_linkable_entities()
        if len(linkable_entities) == 0:
            validation_report["warnings"].append(
                "No entities configured for D365 linking"
            )
        else:
            logger.info(f"D365 linkable entities: {[e.type for e in linkable_entities]}")

        # Validate LLM configuration
        if not schema.llm.provider:
            validation_report["issues"].append("LLM provider not specified")
            validation_report["valid"] = False

        # Validate embedding configuration
        if not schema.embeddings.provider:
            validation_report["issues"].append("Embedding provider not specified")
            validation_report["valid"] = False

        # Log validation results
        if validation_report["valid"]:
            logger.success("✓ Schema validation passed")
            if validation_report["warnings"]:
                logger.warning(f"  {len(validation_report['warnings'])} warnings:")
                for warning in validation_report["warnings"]:
                    logger.warning(f"    - {warning}")
        else:
            logger.error("✗ Schema validation failed")
            logger.error(f"  {len(validation_report['issues'])} issues:")
            for issue in validation_report["issues"]:
                logger.error(f"    - {issue}")

        return validation_report

    def estimate_processing_cost(
        self,
        num_annotations: int,
        avg_annotation_length: int = 500
    ) -> Dict[str, float]:
        """
        Estimate cost for processing annotations

        Args:
            num_annotations: Number of annotations to process
            avg_annotation_length: Average annotation text length in characters

        Returns:
            Dictionary with cost estimates
        """
        schema = self.get_schema()
        return schema.estimate_cost(num_annotations, avg_annotation_length)

    def generate_cypher_schema(self) -> list[str]:
        """
        Generate Cypher statements for Neo4j schema creation

        Returns:
            List of Cypher CREATE CONSTRAINT and CREATE INDEX statements
        """
        schema = self.get_schema()
        statements = []

        # Generate constraints
        for constraint in schema.neo4j_schema.constraints:
            constraint_name = f"{constraint.label.lower()}_{constraint.property}_{constraint.type}"
            cypher = f"""
CREATE CONSTRAINT {constraint_name} IF NOT EXISTS
FOR (n:{constraint.label})
REQUIRE n.{constraint.property} IS {constraint.type.upper()}
""".strip()
            statements.append(cypher)

        # Generate indexes
        for index in schema.neo4j_schema.indexes:
            if index.type == "vector":
                # Vector index (for embeddings)
                index_name = f"{index.label.lower()}_{index.property}_vector_idx"
                cypher = f"""
CREATE VECTOR INDEX {index_name} IF NOT EXISTS
FOR (n:{index.label}) ON (n.{index.property})
OPTIONS {{
  indexConfig: {{
    `vector.dimensions`: {index.dimensions},
    `vector.similarity_function`: '{index.similarity}'
  }}
}}
""".strip()
            else:
                # Regular B-tree index
                index_name = f"{index.label.lower()}_{index.property}_idx"
                cypher = f"""
CREATE INDEX {index_name} IF NOT EXISTS
FOR (n:{index.label})
ON (n.{index.property})
""".strip()

            statements.append(cypher)

        return statements

    def get_extraction_config(self) -> Dict[str, Any]:
        """
        Get extraction configuration as dictionary

        Returns:
            Dictionary with extraction settings
        """
        schema = self.get_schema()
        return {
            "preprocessing": {
                "clean_html": schema.extraction.preprocessing.clean_html,
                "remove_empty_lines": schema.extraction.preprocessing.remove_empty_lines,
                "max_text_length": schema.extraction.preprocessing.max_text_length,
                "min_text_length": schema.extraction.preprocessing.min_text_length
            },
            "entity_extraction": {
                "max_entities": schema.extraction.entity_extraction.max_entities_per_text,
                "confidence_threshold": schema.extraction.entity_extraction.confidence_threshold
            },
            "relationship_extraction": {
                "max_relationships": schema.extraction.relationship_extraction.max_relationships_per_text,
                "confidence_threshold": schema.extraction.relationship_extraction.confidence_threshold
            },
            "entity_resolution": {
                "enabled": schema.extraction.entity_resolution.enabled,
                "merge_threshold": schema.extraction.entity_resolution.merge_threshold
            }
        }

    def print_schema_summary(self):
        """Print a human-readable summary of the schema"""
        schema = self.get_schema()

        print("\n" + "=" * 70)
        print(f"Annotation Knowledge Graph Extraction Schema v{schema.version}")
        print("=" * 70)

        print(f"\n[Description] {schema.description}")

        print(f"\n[LLM Configuration]")
        print(f"   Provider: {schema.llm.provider}")
        if schema.llm.provider == "openai":
            print(f"   Model: {schema.llm.openai.get('model', 'N/A')}")
            print(f"   Temperature: {schema.llm.openai.get('temperature', 'N/A')}")

        print(f"\n[Embedding Configuration]")
        print(f"   Provider: {schema.embeddings.provider}")
        if schema.embeddings.provider == "openai":
            print(f"   Model: {schema.embeddings.openai.get('model', 'N/A')}")
            print(f"   Dimensions: {schema.embeddings.openai.get('dimensions', 'N/A')}")

        print(f"\n[Entity Types] ({len(schema.entities)}):")
        for entity in schema.entities:
            d365_link = f" -> {entity.link_to_d365.entity}" if entity.link_to_d365 else ""
            print(f"   * {entity.type:<15} {entity.description[:50]}...{d365_link}")

        print(f"\n[Relationship Types] ({len(schema.relationships)}):")
        for rel in schema.relationships:
            from_e = rel.from_entity if isinstance(rel.from_entity, str) else ", ".join(rel.from_entity)
            to_e = rel.to_entity if isinstance(rel.to_entity, str) else ", ".join(rel.to_entity)
            print(f"   * {rel.type:<20} ({from_e}) -> ({to_e})")

        print(f"\n[Processing Configuration]")
        print(f"   Batch size: {schema.processing.batch_size}")
        print(f"   Max concurrent requests: {schema.processing.max_concurrent_requests}")
        print(f"   Rate limit: {schema.processing.rate_limit.requests_per_minute} req/min")

        print(f"\n[Cost Estimation]")
        cost_100 = schema.estimate_cost(100)
        cost_1000 = schema.estimate_cost(1000)
        print(f"   100 annotations: ${cost_100['total_cost']:.4f}")
        print(f"   1,000 annotations: ${cost_1000['total_cost']:.4f}")
        print(f"   Cost per annotation: ${cost_100['cost_per_annotation']:.6f}")

        print("\n" + "=" * 70 + "\n")


def load_annotation_kg_schema(config_path: Optional[str] = None) -> AnnotationKGSchema:
    """
    Convenience function to load annotation KG schema

    Args:
        config_path: Path to annotation_kg_schema.yaml

    Returns:
        Validated AnnotationKGSchema instance
    """
    loader = AnnotationKGSchemaLoader(config_path)
    return loader.load_schema()


# Example usage
if __name__ == "__main__":
    # Load schema
    loader = AnnotationKGSchemaLoader()
    schema = loader.load_schema()

    # Validate schema
    validation = loader.validate_schema()

    # Print summary
    loader.print_schema_summary()

    # Estimate costs
    print("\nCost Estimation for Different Volumes:")
    for num_annotations in [100, 1000, 10000, 100000]:
        cost_estimate = loader.estimate_processing_cost(num_annotations)
        print(f"\n{num_annotations:,} annotations:")
        print(f"  Total cost: ${cost_estimate['total_cost']:.2f}")
        print(f"  LLM cost: ${cost_estimate['llm_cost']:.2f}")
        print(f"  Embedding cost: ${cost_estimate['embedding_cost']:.2f}")
        print(f"  Cost per annotation: ${cost_estimate['cost_per_annotation']:.6f}")

    # Generate Cypher schema
    print("\n\nGenerated Cypher Statements:")
    print("=" * 70)
    cypher_statements = loader.generate_cypher_schema()
    for stmt in cypher_statements[:5]:  # Show first 5
        print(f"\n{stmt}\n")
    print(f"\n... ({len(cypher_statements)} total statements)")
