"""
Annotation Knowledge Graph Schema Models

Pydantic models for annotation KG extraction schema configuration.
"""

from typing import Dict, List, Optional, Any, Union, Literal
from pydantic import BaseModel, Field, validator
from enum import Enum


class LLMProvider(str, Enum):
    """Supported LLM providers"""
    OPENAI = "openai"
    AZURE = "azure"
    ANTHROPIC = "anthropic"
    BEDROCK = "bedrock"


class EmbeddingProvider(str, Enum):
    """Supported embedding providers"""
    OPENAI = "openai"
    AZURE = "azure"


class MatchAlgorithm(str, Enum):
    """Entity matching algorithms"""
    EXACT_MATCH = "exact_match"
    NORMALIZED_MATCH = "normalized_match"
    FUZZY_MATCH = "fuzzy_match"
    TOKEN_SET_MATCH = "token_set_match"


class EntityType(str, Enum):
    """Types of entities to extract from annotation text"""
    PERSON = "Person"
    COMPANY = "Company"
    PRODUCT = "Product"
    TECHNOLOGY = "Technology"
    LOCATION = "Location"
    EVENT = "Event"
    PROJECT = "Project"
    DEAL = "Deal"
    ISSUE = "Issue"
    DOCUMENT = "Document"


class D365LinkConfig(BaseModel):
    """Configuration for linking extracted entities to D365 entities"""
    entity: str = Field(..., description="D365 entity type to link to")
    match_fields: List[str] = Field(..., description="Fields to use for matching")
    create_relationship: str = Field(..., description="Relationship type to create")
    confidence_threshold: float = Field(
        0.85,
        ge=0.0,
        le=1.0,
        description="Minimum confidence score for linking"
    )


class EntitySchema(BaseModel):
    """Schema definition for an extractable entity type"""
    type: str = Field(..., description="Entity type name")
    description: str = Field(..., description="Description of the entity type")
    examples: List[str] = Field(default_factory=list, description="Example entities")
    properties: List[str] = Field(default_factory=list, description="Entity properties")
    link_to_d365: Optional[D365LinkConfig] = Field(
        None,
        description="Configuration for linking to D365 entities"
    )


class RelationshipSchema(BaseModel):
    """Schema definition for an extractable relationship type"""
    type: str = Field(..., description="Relationship type name")
    description: str = Field(..., description="Description of the relationship")
    from_entity: Union[str, List[str]] = Field(..., description="Source entity type(s)")
    to_entity: Union[str, List[str]] = Field(..., description="Target entity type(s)")
    examples: List[str] = Field(default_factory=list, description="Example relationships")
    properties: List[str] = Field(default_factory=list, description="Relationship properties")


class LLMConfig(BaseModel):
    """LLM provider configuration"""
    provider: LLMProvider = Field(default=LLMProvider.OPENAI)

    # OpenAI config
    openai: Dict[str, Any] = Field(
        default_factory=lambda: {
            "model": "gpt-4o-mini",
            "temperature": 0.0,
            "max_tokens": 2000
        }
    )

    # Azure config
    azure: Dict[str, Any] = Field(default_factory=dict)

    # Anthropic config
    anthropic: Dict[str, Any] = Field(default_factory=dict)


class EmbeddingConfig(BaseModel):
    """Embedding provider configuration"""
    provider: EmbeddingProvider = Field(default=EmbeddingProvider.OPENAI)

    openai: Dict[str, Any] = Field(
        default_factory=lambda: {
            "model": "text-embedding-3-small",
            "dimensions": 1536
        }
    )

    azure: Dict[str, Any] = Field(default_factory=dict)


class PreprocessingConfig(BaseModel):
    """Text preprocessing configuration"""
    clean_html: bool = Field(default=True, description="Remove HTML tags from text")
    remove_empty_lines: bool = Field(default=True, description="Remove empty lines")
    max_text_length: int = Field(default=10000, description="Maximum text length")
    min_text_length: int = Field(default=50, description="Minimum text length")


class EntityExtractionConfig(BaseModel):
    """Entity extraction configuration"""
    prompt_template: str = Field(..., description="Prompt template for entity extraction")
    max_entities_per_text: int = Field(default=50, description="Max entities to extract")
    confidence_threshold: float = Field(
        default=0.7,
        ge=0.0,
        le=1.0,
        description="Minimum confidence for entity extraction"
    )


class RelationshipExtractionConfig(BaseModel):
    """Relationship extraction configuration"""
    prompt_template: str = Field(..., description="Prompt template for relationship extraction")
    max_relationships_per_text: int = Field(
        default=50,
        description="Max relationships to extract"
    )
    confidence_threshold: float = Field(
        default=0.7,
        ge=0.0,
        le=1.0,
        description="Minimum confidence for relationship extraction"
    )


class EntityResolutionConfig(BaseModel):
    """Entity resolution and deduplication configuration"""
    enabled: bool = Field(default=True, description="Enable entity resolution")
    merge_threshold: float = Field(
        default=0.90,
        ge=0.0,
        le=1.0,
        description="Fuzzy match threshold for merging entities"
    )
    merge_on_fields: Dict[str, List[str]] = Field(
        default_factory=dict,
        description="Fields to use for merging by entity type"
    )


class ContextEnrichmentConfig(BaseModel):
    """Context enrichment configuration"""
    enabled: bool = Field(default=True, description="Enable context enrichment")
    include_annotation_metadata: bool = Field(
        default=True,
        description="Include annotation metadata in context"
    )
    include_parent_entity_info: bool = Field(
        default=True,
        description="Include parent D365 entity information"
    )
    max_context_length: int = Field(
        default=500,
        description="Maximum context length to include"
    )


class ExtractionConfig(BaseModel):
    """Complete extraction configuration"""
    preprocessing: PreprocessingConfig = Field(default_factory=PreprocessingConfig)
    entity_extraction: EntityExtractionConfig
    relationship_extraction: RelationshipExtractionConfig
    entity_resolution: EntityResolutionConfig = Field(default_factory=EntityResolutionConfig)
    context_enrichment: ContextEnrichmentConfig = Field(default_factory=ContextEnrichmentConfig)


class EntityLinkingConfig(BaseModel):
    """Entity linking to D365 configuration"""
    enabled: bool = Field(default=True, description="Enable entity linking")
    fuzzy_matching: bool = Field(default=True, description="Use fuzzy matching")
    match_algorithms: List[MatchAlgorithm] = Field(
        default_factory=lambda: [
            MatchAlgorithm.EXACT_MATCH,
            MatchAlgorithm.NORMALIZED_MATCH,
            MatchAlgorithm.FUZZY_MATCH,
            MatchAlgorithm.TOKEN_SET_MATCH
        ]
    )
    confidence_thresholds: Dict[str, float] = Field(
        default_factory=lambda: {
            "exact_match": 1.0,
            "normalized_match": 0.95,
            "fuzzy_match": 0.85,
            "token_set_match": 0.80
        }
    )


class ParentRelationshipsConfig(BaseModel):
    """Parent D365 entity relationships configuration"""
    enabled: bool = Field(default=True)
    relationship_type: str = Field(default="HAS_NOTE")


class ExtractedEntityRelationshipsConfig(BaseModel):
    """Extracted entity to D365 entity relationships configuration"""
    enabled: bool = Field(default=True)
    confidence_threshold: float = Field(default=0.85, ge=0.0, le=1.0)
    relationship_types: Dict[str, str] = Field(
        default_factory=lambda: {
            "Person_to_Contact": "SAME_AS",
            "Company_to_Account": "SAME_AS",
            "Deal_to_Opportunity": "MENTIONED_IN_NOTE"
        }
    )


class D365IntegrationConfig(BaseModel):
    """D365 integration configuration"""
    entity_linking: EntityLinkingConfig = Field(default_factory=EntityLinkingConfig)
    parent_relationships: ParentRelationshipsConfig = Field(
        default_factory=ParentRelationshipsConfig
    )
    extracted_entity_relationships: ExtractedEntityRelationshipsConfig = Field(
        default_factory=ExtractedEntityRelationshipsConfig
    )


class Neo4jConstraint(BaseModel):
    """Neo4j constraint definition"""
    label: str
    property: str
    type: Literal["unique"] = "unique"


class Neo4jIndex(BaseModel):
    """Neo4j index definition"""
    label: str
    property: str
    type: Optional[Literal["btree", "vector"]] = "btree"
    dimensions: Optional[int] = None
    similarity: Optional[Literal["cosine", "euclidean"]] = None

    @validator("dimensions")
    def validate_vector_dimensions(cls, v, values):
        if values.get("type") == "vector" and v is None:
            raise ValueError("dimensions required for vector index")
        return v


class Neo4jSchemaConfig(BaseModel):
    """Neo4j schema configuration for extracted entities"""
    extracted_entity_labels: Dict[str, str] = Field(
        ...,
        description="Mapping of entity types to Neo4j labels"
    )
    constraints: List[Neo4jConstraint] = Field(default_factory=list)
    indexes: List[Neo4jIndex] = Field(default_factory=list)
    common_properties: Dict[str, str] = Field(
        default_factory=lambda: {
            "id": "STRING",
            "name": "STRING",
            "entity_type": "STRING",
            "source_annotation_id": "STRING",
            "extraction_date": "DATETIME",
            "confidence_score": "FLOAT",
            "text_snippet": "STRING",
            "properties": "MAP",
            "embedding": "VECTOR",
            "merged_count": "INTEGER",
            "mention_count": "INTEGER"
        }
    )


class RateLimitConfig(BaseModel):
    """Rate limiting configuration"""
    requests_per_minute: int = Field(default=60, gt=0)
    tokens_per_minute: int = Field(default=150000, gt=0)


class IncrementalConfig(BaseModel):
    """Incremental processing configuration"""
    enabled: bool = Field(default=True)
    process_new_annotations_only: bool = Field(default=True)
    reprocess_modified_annotations: bool = Field(default=True)


class ProcessingConfig(BaseModel):
    """Processing configuration"""
    batch_size: int = Field(default=10, gt=0, description="Annotations per batch")
    max_concurrent_requests: int = Field(default=5, gt=0, description="Parallel LLM requests")
    retry_on_failure: bool = Field(default=True)
    max_retries: int = Field(default=3, ge=0)
    retry_delay: int = Field(default=5, gt=0, description="Retry delay in seconds")
    rate_limit: RateLimitConfig = Field(default_factory=RateLimitConfig)
    incremental: IncrementalConfig = Field(default_factory=IncrementalConfig)


class QualityMetricsConfig(BaseModel):
    """Quality metrics tracking configuration"""
    track_entity_count: bool = Field(default=True)
    track_relationship_count: bool = Field(default=True)
    track_confidence_distribution: bool = Field(default=True)
    track_extraction_time: bool = Field(default=True)


class CostTrackingConfig(BaseModel):
    """Cost tracking configuration"""
    enabled: bool = Field(default=True)
    track_llm_tokens: bool = Field(default=True)
    track_embedding_tokens: bool = Field(default=True)
    log_costs_per_batch: bool = Field(default=True)


class ValidationConfig(BaseModel):
    """Quality validation configuration"""
    min_entities_per_annotation: int = Field(default=0, ge=0)
    max_entities_per_annotation: int = Field(default=100, gt=0)
    flag_low_confidence_extractions: bool = Field(default=True)
    low_confidence_threshold: float = Field(default=0.6, ge=0.0, le=1.0)


class MonitoringConfig(BaseModel):
    """Monitoring and metrics configuration"""
    quality_metrics: QualityMetricsConfig = Field(default_factory=QualityMetricsConfig)
    cost_tracking: CostTrackingConfig = Field(default_factory=CostTrackingConfig)
    validation: ValidationConfig = Field(default_factory=ValidationConfig)


class UseCaseConfig(BaseModel):
    """Use case configuration"""
    enabled: bool = Field(default=True)
    query_pattern: str = Field(..., description="Cypher query pattern for use case")


class UseCasesConfig(BaseModel):
    """Predefined use cases configuration"""
    founder_discovery: Optional[UseCaseConfig] = None
    tech_stack_analysis: Optional[UseCaseConfig] = None
    relationship_mapping: Optional[UseCaseConfig] = None
    deal_intelligence: Optional[UseCaseConfig] = None
    issue_tracking: Optional[UseCaseConfig] = None


class POCConfig(BaseModel):
    """POC testing configuration"""
    sample_size: int = Field(default=20, gt=0)
    selection_criteria: str = Field(default="Random selection with diverse content")
    evaluation_metrics: List[str] = Field(
        default_factory=lambda: [
            "entity_extraction_accuracy",
            "relationship_extraction_accuracy",
            "entity_linking_accuracy",
            "processing_time",
            "cost_per_annotation"
        ]
    )


class GroundTruthConfig(BaseModel):
    """Ground truth validation configuration"""
    manual_annotation_sample: int = Field(default=10, gt=0)
    compare_with_extraction: bool = Field(default=True)
    calculate_precision_recall: bool = Field(default=True)


class TestingConfig(BaseModel):
    """Testing configuration"""
    poc: POCConfig = Field(default_factory=POCConfig)
    ground_truth: GroundTruthConfig = Field(default_factory=GroundTruthConfig)


class AnnotationKGSchema(BaseModel):
    """Complete annotation knowledge graph extraction schema"""
    version: str = Field(default="1.0.0")
    description: str = Field(
        default="Schema for extracting knowledge graphs from D365 annotation text using LLMs"
    )

    # LLM and embeddings
    llm: LLMConfig
    embeddings: EmbeddingConfig

    # Schema definitions
    entities: List[EntitySchema]
    relationships: List[RelationshipSchema]

    # Extraction configuration
    extraction: ExtractionConfig

    # D365 integration
    d365_integration: D365IntegrationConfig

    # Neo4j schema
    neo4j_schema: Neo4jSchemaConfig

    # Processing
    processing: ProcessingConfig

    # Monitoring
    monitoring: MonitoringConfig

    # Use cases
    use_cases: UseCasesConfig

    # Testing
    testing: TestingConfig

    @validator("entities")
    def validate_entity_types(cls, v):
        """Validate that entity types are unique"""
        entity_types = [e.type for e in v]
        if len(entity_types) != len(set(entity_types)):
            raise ValueError("Duplicate entity types found")
        return v

    @validator("relationships")
    def validate_relationship_types(cls, v):
        """Validate that relationship types are unique"""
        rel_types = [r.type for r in v]
        if len(rel_types) != len(set(rel_types)):
            raise ValueError("Duplicate relationship types found")
        return v

    def get_entity_schema(self, entity_type: str) -> Optional[EntitySchema]:
        """Get entity schema by type"""
        for entity in self.entities:
            if entity.type == entity_type:
                return entity
        return None

    def get_relationship_schema(self, relationship_type: str) -> Optional[RelationshipSchema]:
        """Get relationship schema by type"""
        for relationship in self.relationships:
            if relationship.type == relationship_type:
                return relationship
        return None

    def get_linkable_entities(self) -> List[EntitySchema]:
        """Get entities that can be linked to D365"""
        return [e for e in self.entities if e.link_to_d365 is not None]

    def get_entity_types_list(self) -> List[str]:
        """Get list of all entity type names"""
        return [e.type for e in self.entities]

    def get_relationship_types_list(self) -> List[str]:
        """Get list of all relationship type names"""
        return [r.type for r in self.relationships]

    def get_neo4j_label(self, entity_type: str) -> Optional[str]:
        """Get Neo4j label for entity type"""
        return self.neo4j_schema.extracted_entity_labels.get(entity_type)

    def estimate_cost(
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
        # Rough token estimate (1 token ≈ 4 characters)
        avg_tokens_per_annotation = avg_annotation_length / 4

        # LLM costs (GPT-4o-mini pricing)
        input_cost_per_1m = 0.15  # $0.15 per 1M input tokens
        output_cost_per_1m = 0.60  # $0.60 per 1M output tokens

        # Estimate output tokens (entity + relationship extraction)
        estimated_output_tokens = 500  # Conservative estimate

        # Total tokens
        total_input_tokens = num_annotations * avg_tokens_per_annotation
        total_output_tokens = num_annotations * estimated_output_tokens

        # LLM costs
        llm_input_cost = (total_input_tokens / 1_000_000) * input_cost_per_1m
        llm_output_cost = (total_output_tokens / 1_000_000) * output_cost_per_1m
        total_llm_cost = llm_input_cost + llm_output_cost

        # Embedding costs (text-embedding-3-small: $0.02 per 1M tokens)
        embedding_cost_per_1m = 0.02
        # Assume we embed each extracted entity (avg 50 tokens per entity, avg 5 entities)
        entities_per_annotation = 5
        tokens_per_entity = 50
        total_embedding_tokens = num_annotations * entities_per_annotation * tokens_per_entity
        total_embedding_cost = (total_embedding_tokens / 1_000_000) * embedding_cost_per_1m

        # Total cost
        total_cost = total_llm_cost + total_embedding_cost

        return {
            "total_cost": round(total_cost, 4),
            "llm_cost": round(total_llm_cost, 4),
            "embedding_cost": round(total_embedding_cost, 4),
            "cost_per_annotation": round(total_cost / num_annotations, 6),
            "num_annotations": num_annotations,
            "estimated_input_tokens": int(total_input_tokens),
            "estimated_output_tokens": int(total_output_tokens),
            "estimated_embedding_tokens": int(total_embedding_tokens)
        }
