"""
Annotation Knowledge Graph Builder

Extracts entities and relationships from D365 annotation text using LLMs.
"""

from __future__ import annotations
import uuid
from typing import List, Dict, Any, Optional, Tuple, TYPE_CHECKING
from pathlib import Path
from datetime import datetime
from loguru import logger

# Import when neo4j-graphrag is available
HAS_GRAPHRAG = False
if TYPE_CHECKING:
    from neo4j_graphrag.llm import OpenAILLM, LLMInterface
    from neo4j_graphrag.embeddings import OpenAIEmbeddings
    from neo4j_graphrag.experimental.pipeline.kg_builder import SimpleKGPipeline

try:
    from neo4j_graphrag.llm import OpenAILLM, LLMInterface
    from neo4j_graphrag.embeddings import OpenAIEmbeddings
    from neo4j_graphrag.experimental.pipeline.kg_builder import SimpleKGPipeline
    HAS_GRAPHRAG = True
except ImportError:
    HAS_GRAPHRAG = False
    logger.warning("neo4j-graphrag not installed. Install with: pip install neo4j-graphrag")

from src.models.annotation_kg_schema import AnnotationKGSchema, EntitySchema, RelationshipSchema
from src.utils.annotation_kg_schema_loader import load_annotation_kg_schema
from src.utils.text_preprocessor import TextPreprocessor


class ExtractedEntity:
    """Represents an extracted entity from annotation text"""

    def __init__(
        self,
        entity_id: str,
        entity_type: str,
        name: str,
        properties: Dict[str, Any],
        confidence_score: float,
        text_snippet: str,
        source_annotation_id: str
    ):
        self.id = entity_id
        self.entity_type = entity_type
        self.name = name
        self.properties = properties
        self.confidence_score = confidence_score
        self.text_snippet = text_snippet
        self.source_annotation_id = source_annotation_id
        self.extraction_date = datetime.utcnow()
        self.merged_count = 0
        self.mention_count = 1

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for Neo4j"""
        return {
            'id': self.id,
            'entity_type': self.entity_type,
            'name': self.name,
            'properties': self.properties,
            'confidence_score': self.confidence_score,
            'text_snippet': self.text_snippet,
            'source_annotation_id': self.source_annotation_id,
            'extraction_date': self.extraction_date.isoformat(),
            'merged_count': self.merged_count,
            'mention_count': self.mention_count
        }


class ExtractedRelationship:
    """Represents an extracted relationship between entities"""

    def __init__(
        self,
        relationship_id: str,
        relationship_type: str,
        from_entity_id: str,
        to_entity_id: str,
        properties: Dict[str, Any],
        confidence_score: float,
        source_annotation_id: str
    ):
        self.id = relationship_id
        self.relationship_type = relationship_type
        self.from_entity_id = from_entity_id
        self.to_entity_id = to_entity_id
        self.properties = properties
        self.confidence_score = confidence_score
        self.source_annotation_id = source_annotation_id
        self.extraction_date = datetime.utcnow()

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for Neo4j"""
        return {
            'id': self.id,
            'relationship_type': self.relationship_type,
            'from_entity_id': self.from_entity_id,
            'to_entity_id': self.to_entity_id,
            'properties': self.properties,
            'confidence_score': self.confidence_score,
            'source_annotation_id': self.source_annotation_id,
            'extraction_date': self.extraction_date.isoformat()
        }


class AnnotationKGBuilder:
    """
    Builds knowledge graphs from D365 text content using LLMs

    Supports entity extraction from:
    - Annotations (notetext field)
    - Phone Calls (description field)
    - Appointments (description field)
    - Emails (description field)
    """

    def __init__(
        self,
        schema_config_path: Optional[str] = None,
        llm: Optional[Any] = None,
        embeddings: Optional[Any] = None,
        neo4j_driver: Optional[Any] = None
    ):
        """
        Initialize annotation KG builder

        Args:
            schema_config_path: Path to annotation_kg_schema.yaml
            llm: Optional pre-configured LLM instance
            embeddings: Optional pre-configured embeddings instance
            neo4j_driver: Optional Neo4j driver for pipeline (if not provided, will extract without loading)
        """
        if not HAS_GRAPHRAG:
            raise ImportError(
                "neo4j-graphrag is required. Install with: pip install neo4j-graphrag"
            )

        # Load schema configuration
        self.schema = load_annotation_kg_schema(schema_config_path)
        logger.info(f"Loaded schema: {self.schema.version}")

        # Initialize text preprocessor
        self.preprocessor = TextPreprocessor(
            clean_html=self.schema.extraction.preprocessing.clean_html,
            remove_empty_lines=self.schema.extraction.preprocessing.remove_empty_lines,
            max_text_length=self.schema.extraction.preprocessing.max_text_length,
            min_text_length=self.schema.extraction.preprocessing.min_text_length
        )

        # Initialize LLM
        self.llm = llm if llm else self._initialize_llm()

        # Initialize embeddings
        self.embeddings = embeddings if embeddings else self._initialize_embeddings()

        # Store Neo4j driver (optional)
        self.neo4j_driver = neo4j_driver

        # Initialize SimpleKGPipeline (will be created when needed)
        self.pipeline: Optional[Any] = None

        # Statistics
        self.stats = {
            'annotations_processed': 0,
            'annotations_skipped': 0,
            'entities_extracted': 0,
            'relationships_extracted': 0,
            'total_tokens_used': 0,
            'total_cost': 0.0
        }

    def _initialize_llm(self) -> Any:
        """Initialize LLM based on schema configuration"""
        import os

        # Load .env file if it exists
        try:
            from dotenv import load_dotenv
            env_path = Path(__file__).parent.parent.parent / '.env'
            if env_path.exists():
                load_dotenv(env_path)
                logger.debug(f"Loaded environment variables from {env_path}")
        except ImportError:
            logger.debug("python-dotenv not installed, using system environment variables only")

        provider = self.schema.llm.provider.value

        if provider == "openai":
            config = self.schema.llm.openai
            api_key = os.getenv("OPENAI_API_KEY")
            if not api_key:
                raise ValueError(
                    "OPENAI_API_KEY not found. Add it to:\n"
                    "  1. .env file: OPENAI_API_KEY=sk-...\n"
                    "  2. Or set environment variable: set OPENAI_API_KEY=sk-..."
                )

            logger.info(f"Initializing OpenAI LLM: {config.get('model')}")
            return OpenAILLM(
                model_name=config.get('model', 'gpt-4o-mini'),
                model_params={
                    'temperature': config.get('temperature', 0.0),
                    'max_tokens': config.get('max_tokens', 2000)
                }
            )

        elif provider == "azure":
            # Azure OpenAI implementation
            config = self.schema.llm.azure
            api_key = os.getenv("AZURE_OPENAI_API_KEY")
            endpoint = os.getenv("AZURE_OPENAI_ENDPOINT")
            if not api_key or not endpoint:
                raise ValueError(
                    "Azure OpenAI credentials not found. Add to .env file:\n"
                    "  AZURE_OPENAI_API_KEY=your-key\n"
                    "  AZURE_OPENAI_ENDPOINT=https://your-resource.openai.azure.com/"
                )

            # Azure implementation here (when neo4j-graphrag supports it)
            raise NotImplementedError("Azure OpenAI support coming soon")

        elif provider == "anthropic":
            # Anthropic implementation
            raise NotImplementedError("Anthropic support coming soon")

        else:
            raise ValueError(f"Unsupported LLM provider: {provider}")

    def _initialize_embeddings(self) -> Any:
        """Initialize embeddings based on schema configuration"""
        import os

        # .env already loaded in _initialize_llm
        provider = self.schema.embeddings.provider.value

        if provider == "openai":
            config = self.schema.embeddings.openai
            api_key = os.getenv("OPENAI_API_KEY")
            if not api_key:
                raise ValueError(
                    "OPENAI_API_KEY not found. Add it to:\n"
                    "  1. .env file: OPENAI_API_KEY=sk-...\n"
                    "  2. Or set environment variable: set OPENAI_API_KEY=sk-..."
                )

            logger.info(f"Initializing OpenAI embeddings: {config.get('model')}")
            return OpenAIEmbeddings(
                model=config.get('model', 'text-embedding-3-small')
            )

        elif provider == "azure":
            # Azure embeddings implementation
            raise NotImplementedError("Azure embeddings support coming soon")

        else:
            raise ValueError(f"Unsupported embedding provider: {provider}")

    def _create_pipeline(self) -> Any:
        """Create SimpleKGPipeline with schema configuration"""
        if not HAS_GRAPHRAG:
            raise ImportError("neo4j-graphrag is required but not installed")

        logger.info("Creating SimpleKGPipeline...")

        # Build entity types list - SimpleKGPipeline expects just entity type names as strings
        entity_types = [entity.type for entity in self.schema.entities]

        # Build relationship types list - SimpleKGPipeline expects just relationship names as strings
        relationship_types = [rel.type for rel in self.schema.relationships]

        # Create pipeline - driver is required by SimpleKGPipeline
        if not self.neo4j_driver:
            raise ValueError(
                "Neo4j driver required for SimpleKGPipeline. "
                "Pass neo4j_driver parameter to AnnotationKGBuilder.__init__()"
            )

        logger.debug(f"Entity types: {entity_types}")
        logger.debug(f"Relationship types: {relationship_types}")

        pipeline = SimpleKGPipeline(
            llm=self.llm,
            driver=self.neo4j_driver,
            embedder=self.embeddings,
            entities=entity_types,
            relations=relationship_types,
            from_pdf=False
        )

        logger.success(f"Pipeline created with {len(entity_types)} entity types, "
                      f"{len(relationship_types)} relationship types")

        return pipeline

    async def extract_from_annotation(
        self,
        annotation_id: str,
        notetext: str,
        subject: Optional[str] = None,
        parent_entity_type: Optional[str] = None,
        parent_entity_name: Optional[str] = None,
        created_on: Optional[str] = None
    ) -> Tuple[List[ExtractedEntity], List[ExtractedRelationship]]:
        """
        Extract entities and relationships from a single annotation

        Args:
            annotation_id: D365 annotation ID
            notetext: Annotation text content
            subject: Annotation subject
            parent_entity_type: Type of parent D365 entity (Account, Contact, etc.)
            parent_entity_name: Name of parent entity
            created_on: Creation date

        Returns:
            Tuple of (extracted_entities, extracted_relationships)
        """
        # Build context
        context = {}
        if parent_entity_type and parent_entity_name:
            context['parent_entity_type'] = parent_entity_type
            context['parent_entity_name'] = parent_entity_name
        if subject:
            context['subject'] = subject
        if created_on:
            context['created_on'] = created_on

        # Preprocess text
        cleaned_text = self.preprocessor.preprocess(notetext, context)

        if not cleaned_text:
            logger.debug(f"Skipping annotation {annotation_id}: text too short or invalid")
            self.stats['annotations_skipped'] += 1
            return [], []

        # Create pipeline if not exists
        if self.pipeline is None:
            self.pipeline = self._create_pipeline()

        # Extract entities and relationships using SimpleKGPipeline
        try:
            logger.debug(f"Extracting from annotation {annotation_id}...")

            # Run extraction - SimpleKGPipeline uses run_async method
            # We're already in an async context, so use await instead of asyncio.run()
            result = await self.pipeline.run_async(text=cleaned_text)

            # Debug: Log the result structure
            logger.info(f"🔍 Pipeline result: {result.result}")

            # The SimpleKGPipeline writes entities directly to Neo4j
            # The result contains statistics about what was written
            nodes_created = result.result.get('resolver', {}).get('number_of_created_nodes', 0)
            nodes_resolved = result.result.get('resolver', {}).get('number_of_nodes_to_resolve', 0)

            logger.success(f"✅ Pipeline wrote {nodes_created} nodes directly to Neo4j ({nodes_resolved} total resolved)")

            # TODO: Query Neo4j to get the created entities and relationships
            # For now, we return empty lists since entities are already in Neo4j
            entities = []
            relationships = []

            # Update stats
            self.stats['annotations_processed'] += 1
            self.stats['entities_extracted'] += nodes_created
            self.stats['relationships_extracted'] += 0  # Relationships stats not available yet

            logger.info(
                f"Annotation {annotation_id}: wrote {nodes_created} nodes directly to Neo4j "
                f"(entities/relationships already persisted by pipeline)"
            )

            return entities, relationships

        except Exception as e:
            logger.error(f"Failed to extract from annotation {annotation_id}: {e}")
            logger.exception("Full traceback:")
            self.stats['annotations_skipped'] += 1
            return [], []

    async def extract_from_activity(
        self,
        activity_id: str,
        activity_type: str,
        text_content: str,
        subject: Optional[str] = None,
        regarding_entity_type: Optional[str] = None,
        regarding_entity_name: Optional[str] = None,
        created_on: Optional[str] = None
    ) -> Tuple[List[ExtractedEntity], List[ExtractedRelationship]]:
        """
        Extract entities and relationships from D365 activity text (PhoneCall, Appointment, Email)

        Args:
            activity_id: D365 activity ID
            activity_type: Type of activity (PhoneCall, Appointment, Email)
            text_content: Activity description/body content
            subject: Activity subject
            regarding_entity_type: Type of regarding entity (Account, Contact, Lead, etc.)
            regarding_entity_name: Name of regarding entity
            created_on: Creation date

        Returns:
            Tuple of (extracted_entities, extracted_relationships)
        """
        # Build context
        context = {
            'activity_type': activity_type
        }
        if regarding_entity_type and regarding_entity_name:
            context['regarding_entity_type'] = regarding_entity_type
            context['regarding_entity_name'] = regarding_entity_name
        if subject:
            context['subject'] = subject
        if created_on:
            context['created_on'] = created_on

        # Preprocess text
        cleaned_text = self.preprocessor.preprocess(text_content, context)

        if not cleaned_text:
            logger.debug(f"Skipping {activity_type} {activity_id}: text too short or invalid")
            self.stats['annotations_skipped'] += 1
            return [], []

        # Create pipeline if not exists
        if self.pipeline is None:
            self.pipeline = self._create_pipeline()

        # Extract entities and relationships using SimpleKGPipeline
        try:
            logger.debug(f"Extracting from {activity_type} {activity_id}...")

            result = await self.pipeline.run_async(text=cleaned_text)

            nodes_created = result.result.get('resolver', {}).get('number_of_created_nodes', 0)
            nodes_resolved = result.result.get('resolver', {}).get('number_of_nodes_to_resolve', 0)

            logger.success(f"✅ Pipeline wrote {nodes_created} nodes directly to Neo4j ({nodes_resolved} total resolved)")

            entities = []
            relationships = []

            # Update stats
            self.stats['annotations_processed'] += 1  # Using same stat counter
            self.stats['entities_extracted'] += nodes_created
            self.stats['relationships_extracted'] += 0

            logger.info(
                f"{activity_type} {activity_id}: wrote {nodes_created} nodes directly to Neo4j "
                f"(entities/relationships already persisted by pipeline)"
            )

            return entities, relationships

        except Exception as e:
            logger.error(f"Failed to extract from {activity_type} {activity_id}: {e}")
            logger.exception("Full traceback:")
            self.stats['annotations_skipped'] += 1
            return [], []

    def _parse_entities(
        self,
        extraction_result: Any,
        annotation_id: str,
        text_snippet: str
    ) -> List[ExtractedEntity]:
        """
        Parse entities from SimpleKGPipeline result

        Args:
            extraction_result: Pipeline extraction result
            annotation_id: Source annotation ID
            text_snippet: Text snippet for reference

        Returns:
            List of ExtractedEntity objects
        """
        entities = []

        # Extract entities from result (structure depends on neo4j-graphrag version)
        # This is a placeholder - actual implementation depends on the library API
        if hasattr(extraction_result, 'entities'):
            for entity_data in extraction_result.entities:
                entity = ExtractedEntity(
                    entity_id=str(uuid.uuid4()),
                    entity_type=entity_data.get('type', 'Unknown'),
                    name=entity_data.get('name', ''),
                    properties=entity_data.get('properties', {}),
                    confidence_score=entity_data.get('confidence', 0.8),
                    text_snippet=text_snippet,
                    source_annotation_id=annotation_id
                )
                entities.append(entity)

        return entities

    def _parse_relationships(
        self,
        extraction_result: Any,
        annotation_id: str,
        entities: List[ExtractedEntity]
    ) -> List[ExtractedRelationship]:
        """
        Parse relationships from SimpleKGPipeline result

        Args:
            extraction_result: Pipeline extraction result
            annotation_id: Source annotation ID
            entities: List of extracted entities for ID mapping

        Returns:
            List of ExtractedRelationship objects
        """
        relationships = []

        # Extract relationships from result
        if hasattr(extraction_result, 'relationships'):
            for rel_data in extraction_result.relationships:
                relationship = ExtractedRelationship(
                    relationship_id=str(uuid.uuid4()),
                    relationship_type=rel_data.get('type', 'RELATED_TO'),
                    from_entity_id=rel_data.get('from_id', ''),
                    to_entity_id=rel_data.get('to_id', ''),
                    properties=rel_data.get('properties', {}),
                    confidence_score=rel_data.get('confidence', 0.8),
                    source_annotation_id=annotation_id
                )
                relationships.append(relationship)

        return relationships

    async def extract_from_annotations_batch(
        self,
        annotations: List[Dict[str, Any]]
    ) -> Tuple[List[ExtractedEntity], List[ExtractedRelationship]]:
        """
        Extract entities and relationships from a batch of annotations

        Args:
            annotations: List of annotation dictionaries with keys:
                - annotationid
                - notetext
                - subject (optional)
                - parent_entity_type (optional)
                - parent_entity_name (optional)
                - createdon (optional)

        Returns:
            Tuple of (all_entities, all_relationships)
        """
        all_entities = []
        all_relationships = []

        logger.info(f"Processing batch of {len(annotations)} annotations...")

        for annotation in annotations:
            entities, relationships = await self.extract_from_annotation(
                annotation_id=annotation.get('annotationid'),
                notetext=annotation.get('notetext', ''),
                subject=annotation.get('subject'),
                parent_entity_type=annotation.get('parent_entity_type'),
                parent_entity_name=annotation.get('parent_entity_name'),
                created_on=annotation.get('createdon')
            )

            all_entities.extend(entities)
            all_relationships.extend(relationships)

        logger.success(
            f"Batch complete: {len(all_entities)} entities, "
            f"{len(all_relationships)} relationships"
        )

        return all_entities, all_relationships

    def get_statistics(self) -> Dict[str, Any]:
        """Get extraction statistics"""
        return self.stats.copy()

    def reset_statistics(self):
        """Reset statistics counters"""
        self.stats = {
            'annotations_processed': 0,
            'annotations_skipped': 0,
            'entities_extracted': 0,
            'relationships_extracted': 0,
            'total_tokens_used': 0,
            'total_cost': 0.0
        }


# Example usage
if __name__ == "__main__":
    # This is a placeholder - actual usage requires OpenAI API key
    print("AnnotationKGBuilder class defined")
    print("To use:")
    print("  1. Set OPENAI_API_KEY environment variable")
    print("  2. Create builder: builder = AnnotationKGBuilder()")
    print("  3. Extract: entities, rels = builder.extract_from_annotation(...)")
