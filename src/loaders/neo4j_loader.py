"""
Neo4j Main Loader - Orchestrates Complete Data Loading

This module provides the main loader class that orchestrates the complete loading
of D365 data into Neo4j, including nodes, relationships, and batch processing.
"""

from typing import Dict, List, Any, Optional, Tuple
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
import time
from loguru import logger

from .neo4j_connection import Neo4jConnectionManager
from .node_loader import NodeLoader, NodeLoadingResult
from .relationship_loader import RelationshipLoader, RelationshipLoadingResult
from .relationship_builder_from_nodes import NodeRelationshipBuilder
from .activityparty_transformer import ActivityPartyTransformer
from .activity_id_mapper import ActivityIdMapper
from ..transformers.graph_transformer import GraphTransformationResult, TransformationResult


@dataclass
class LoadingStats:
    """Overall loading statistics"""
    total_entities: int = 0
    total_nodes_loaded: int = 0
    total_relationships_loaded: int = 0
    successful_entities: int = 0
    failed_entities: int = 0
    loading_time_seconds: float = 0.0
    errors: List[str] = field(default_factory=list)


@dataclass
class EntityLoadingResult:
    """Result of loading a single entity"""
    entity_name: str
    node_result: Optional[NodeLoadingResult] = None
    relationship_results: List[RelationshipLoadingResult] = field(default_factory=list)
    success: bool = False
    error_message: Optional[str] = None


@dataclass
class CompleteLoadingResult:
    """Result of complete loading operation"""
    stats: LoadingStats
    entity_results: Dict[str, EntityLoadingResult]
    metadata: Dict[str, Any]


class Neo4jLoader:
    """
    Main Neo4j loader that orchestrates the complete loading of D365 data,
    including nodes, relationships, and comprehensive batch processing.
    """

    def __init__(self, connection_manager: Optional[Neo4jConnectionManager] = None):
        """Initialize Neo4j loader"""
        self.connection_manager = connection_manager or Neo4jConnectionManager()
        self.node_loader = NodeLoader(self.connection_manager)
        self.relationship_loader = RelationshipLoader(self.connection_manager)
        self.relationship_builder = NodeRelationshipBuilder()
        self.activityparty_transformer = ActivityPartyTransformer()

    async def connect(self) -> bool:
        """Connect to Neo4j database"""
        return await self.connection_manager.connect()

    async def disconnect(self):
        """Disconnect from Neo4j database"""
        await self.connection_manager.disconnect()

    def load_from_transformation_result(self, transformation_result: GraphTransformationResult) -> CompleteLoadingResult:
        """
        Load complete graph from transformation result

        Args:
            transformation_result: Result from graph transformation

        Returns:
            Complete loading result with statistics
        """
        start_time = time.time()
        stats = LoadingStats()
        entity_results = {}

        logger.info(f"Starting complete graph loading: {transformation_result.total_entities} entities, "
                   f"{transformation_result.total_nodes} nodes, {transformation_result.total_relationships} relationships")

        try:
            # Load entities sequentially to maintain referential integrity
            for entity_name, entity_transformation in transformation_result.entity_results.items():
                logger.info(f"Loading entity: {entity_name}")

                entity_result = self._load_single_entity(entity_transformation)
                entity_results[entity_name] = entity_result

                stats.total_entities += 1
                if entity_result.success:
                    stats.successful_entities += 1
                    if entity_result.node_result:
                        stats.total_nodes_loaded += entity_result.node_result.stats.successful_loads
                    for rel_result in entity_result.relationship_results:
                        stats.total_relationships_loaded += rel_result.stats.successful_loads
                else:
                    stats.failed_entities += 1
                    if entity_result.error_message:
                        stats.errors.append(f"{entity_name}: {entity_result.error_message}")

            # Calculate performance metrics
            end_time = time.time()
            stats.loading_time_seconds = end_time - start_time

            logger.success(f"Completed graph loading: {stats.successful_entities}/{stats.total_entities} entities, "
                          f"{stats.total_nodes_loaded} nodes, {stats.total_relationships_loaded} relationships loaded")

        except Exception as e:
            error_msg = f"Critical error during graph loading: {str(e)}"
            stats.errors.append(error_msg)
            logger.error(error_msg)

        return CompleteLoadingResult(
            stats=stats,
            entity_results=entity_results,
            metadata={
                'loading_start_time': datetime.fromtimestamp(start_time).isoformat(),
                'loading_end_time': datetime.now().isoformat(),
                'total_transformation_time': transformation_result.transformation_summary.get('total_time_seconds', 0),
                'overall_quality_score': transformation_result.overall_quality_score
            }
        )

    def _load_single_entity(self, transformation_result: TransformationResult) -> EntityLoadingResult:
        """Load a single entity with its nodes and relationships"""
        entity_result = EntityLoadingResult(entity_name=transformation_result.entity_name)

        try:
            # Load nodes first
            if transformation_result.nodes:
                logger.info(f"Loading {len(transformation_result.nodes)} nodes for {transformation_result.entity_name}")
                entity_result.node_result = self.node_loader.load_nodes_from_transformation(transformation_result)

                if entity_result.node_result.stats.failed_loads > 0:
                    logger.warning(f"Some nodes failed to load for {transformation_result.entity_name}: "
                                 f"{entity_result.node_result.stats.failed_loads} failures")

            # Load relationships
            if transformation_result.relationships:
                logger.info(f"Loading {len(transformation_result.relationships)} relationships for {transformation_result.entity_name}")

                # Group relationships by type
                relationships_by_type = {}
                for rel in transformation_result.relationships:
                    rel_type = rel.relationship_type
                    if rel_type not in relationships_by_type:
                        relationships_by_type[rel_type] = []
                    relationships_by_type[rel_type].append(rel)

                # Load each relationship type
                for rel_type, rels in relationships_by_type.items():
                    rel_result = self.relationship_loader.load_relationships_from_records(rels, rel_type)
                    entity_result.relationship_results.append(rel_result)

                    if rel_result.stats.failed_loads > 0:
                        logger.warning(f"Some {rel_type} relationships failed to load: {rel_result.stats.failed_loads} failures")

            # Determine overall success
            node_success = (not entity_result.node_result or
                          entity_result.node_result.stats.successful_loads > 0)
            rel_success = (not entity_result.relationship_results or
                          any(r.stats.successful_loads > 0 for r in entity_result.relationship_results))

            entity_result.success = node_success and rel_success

            if entity_result.success:
                logger.success(f"Successfully loaded entity: {transformation_result.entity_name}")
            else:
                entity_result.error_message = "Failed to load nodes or relationships"
                logger.error(f"Failed to load entity: {transformation_result.entity_name}")

        except Exception as e:
            entity_result.success = False
            entity_result.error_message = str(e)
            logger.error(f"Error loading entity {transformation_result.entity_name}: {e}")

        return entity_result

    async def load_from_files(
        self,
        data_directory: Path,
        entity_names: Optional[List[str]] = None,
        enrich_annotations: bool = False,
        enrich_sample_limit: Optional[int] = None
    ) -> CompleteLoadingResult:
        """
        Load data directly from files without transformation

        Args:
            data_directory: Directory containing data files
            entity_names: List of entity names to load (default: all found)
            enrich_annotations: If True, extract entities from annotation text using LLMs
            enrich_sample_limit: Limit annotation enrichment to N samples (for testing)

        Returns:
            Complete loading result
        """
        start_time = time.time()
        stats = LoadingStats()
        entity_results = {}

        logger.info(f"Loading data from directory: {data_directory}")

        try:
            # Find data files
            if entity_names:
                files_to_process = []
                for entity_name in entity_names:
                    entity_dir = data_directory / entity_name
                    if entity_dir.exists():
                        # Get data files but exclude summary files
                        parquet_files = list(entity_dir.glob("*.parquet"))
                        json_files = [f for f in entity_dir.glob("*.json") if f.name != "summary.json"]
                        jsonl_files = list(entity_dir.glob("*.jsonl"))
                        files_to_process.extend(parquet_files + json_files + jsonl_files)
            else:
                # Get data files but exclude summary and metadata files
                parquet_files = list(data_directory.glob("**/*.parquet"))
                json_files = [f for f in data_directory.glob("**/*.json")
                             if f.name not in ("summary.json", "metadata.json")]
                jsonl_files = list(data_directory.glob("**/*.jsonl"))
                files_to_process = parquet_files + json_files + jsonl_files

            if not files_to_process:
                logger.warning(f"No data files found in {data_directory}")

            # Group files by entity
            files_by_entity = {}
            for file_path in files_to_process:
                # Skip metadata files at root level
                if file_path.name in ("metadata.json", "summary.json"):
                    continue

                # Extract entity name from path structure
                if file_path.parent.name != data_directory.name:
                    entity_name = file_path.parent.name
                else:
                    # Fallback: extract from filename
                    entity_name = file_path.stem.split('_')[0]

                if entity_name not in files_by_entity:
                    files_by_entity[entity_name] = []
                files_by_entity[entity_name].append(file_path)

            # Build activity ID to type mapping first (needed for ActivityParty transformation)
            logger.info("Building activity ID to type mappings...")
            activity_mapper = ActivityIdMapper()
            activity_mapper.load_mappings_from_files(data_directory)

            # Collect ActivityParty records for relationship transformation
            activityparty_records = []

            # Load each entity
            for entity_name, files in files_by_entity.items():
                # Skip ActivityParty - we'll transform them into relationships instead
                if entity_name == 'activityparty':
                    logger.info(f"Collecting {len(files)} ActivityParty files for relationship transformation")
                    for file_path in files:
                        try:
                            records = self._read_nodes_from_file(file_path)
                            activityparty_records.extend(records)
                        except Exception as e:
                            logger.warning(f"Could not read ActivityParty file {file_path}: {e}")
                    # Mark as successful without creating nodes
                    entity_result = EntityLoadingResult(entity_name=entity_name, success=True)
                    entity_results[entity_name] = entity_result
                    stats.total_entities += 1
                    stats.successful_entities += 1
                    continue

                logger.info(f"Loading entity {entity_name} from {len(files)} files")

                entity_result = EntityLoadingResult(entity_name=entity_name)

                try:
                    # Load files for this entity
                    for file_path in files:
                        node_result = self.node_loader.load_nodes_from_file(file_path, entity_name)
                        if entity_result.node_result:
                            # Combine results if multiple files
                            entity_result.node_result.stats.total_nodes_processed += node_result.stats.total_nodes_processed
                            entity_result.node_result.stats.successful_loads += node_result.stats.successful_loads
                            entity_result.node_result.stats.failed_loads += node_result.stats.failed_loads
                            entity_result.node_result.loaded_node_ids.update(node_result.loaded_node_ids)
                            entity_result.node_result.failed_node_ids.update(node_result.failed_node_ids)
                        else:
                            entity_result.node_result = node_result

                    entity_result.success = (entity_result.node_result and
                                           entity_result.node_result.stats.successful_loads > 0)

                except Exception as e:
                    entity_result.success = False
                    entity_result.error_message = str(e)
                    logger.error(f"Error loading entity {entity_name} from files: {e}")

                entity_results[entity_name] = entity_result
                stats.total_entities += 1

                if entity_result.success:
                    stats.successful_entities += 1
                    if entity_result.node_result:
                        stats.total_nodes_loaded += entity_result.node_result.stats.successful_loads
                else:
                    stats.failed_entities += 1
                    if entity_result.error_message:
                        stats.errors.append(f"{entity_name}: {entity_result.error_message}")

            # Enrich entities if requested (annotations, phonecalls, appointments)
            if enrich_annotations:
                enrichable_entities = {
                    'annotation': 'notetext',
                    'phonecall': 'description',
                    'appointment': 'description'
                }

                for entity_name, text_field in enrichable_entities.items():
                    if entity_name in files_by_entity:
                        entity_display = entity_name.capitalize()
                        logger.info(f"🔬 Starting {entity_display} enrichment with LLM extraction...")
                        try:
                            enrichment_stats = await self._enrich_activities_from_files(
                                files_by_entity[entity_name],
                                entity_type=entity_name,
                                text_field=text_field,
                                sample_limit=enrich_sample_limit
                            )

                            if enrichment_stats:
                                logger.success(f"✅ {entity_display} enrichment completed:")
                                logger.info(f"   Records processed: {enrichment_stats.get('records_processed', 0)}")
                                logger.info(f"   Entities extracted: {enrichment_stats.get('entities_extracted', 0)}")
                                logger.info(f"   Relationships extracted: {enrichment_stats.get('relationships_extracted', 0)}")
                                logger.info(f"   Enrichment time: {enrichment_stats.get('enrichment_time_seconds', 0):.1f}s")

                                # Update loading stats with enrichment data
                                stats.total_nodes_loaded += enrichment_stats.get('entities_loaded', 0)
                                stats.total_relationships_loaded += enrichment_stats.get('relationships_loaded', 0)
                            else:
                                logger.warning(f"⚠️  {entity_display} enrichment skipped - check requirements above")
                        except ImportError as e:
                            error_msg = f"{entity_display} enrichment requires additional packages: {str(e)}"
                            logger.error(f"❌ {error_msg}")
                            logger.info("Install with: pip install neo4j-graphrag openai beautifulsoup4 html2text")
                            stats.errors.append(error_msg)
                        except Exception as e:
                            logger.error(f"❌ {entity_display} enrichment failed: {e}")
                            stats.errors.append(f"{entity_display} enrichment error: {str(e)}")

            # After loading all nodes, build and load relationships
            logger.info("Building relationships from loaded nodes...")
            try:
                all_relationships = []

                # Re-read node data from files for relationship building (skip activityparty)
                all_loaded_nodes = []
                for entity_name, file_paths in files_by_entity.items():
                    if entity_name == 'activityparty':
                        continue  # Already collected above
                    for file_path in file_paths:
                        try:
                            nodes = self._read_nodes_from_file(file_path)
                            all_loaded_nodes.extend(nodes)
                        except Exception as e:
                            logger.warning(f"Could not read {file_path} for relationship building: {e}")

                # Build relationships from node lookup fields
                if all_loaded_nodes:
                    logger.info(f"Building relationships from {len(all_loaded_nodes)} nodes...")
                    relationships = self.relationship_builder.build_relationships_from_nodes(all_loaded_nodes)
                    all_relationships.extend(relationships)
                    logger.info(f"Built {len(relationships)} lookup-based relationships")
                else:
                    logger.warning("No nodes available for relationship building")

                # Transform ActivityParty records into relationships
                if activityparty_records:
                    logger.info(f"Transforming {len(activityparty_records)} ActivityParty records into relationships...")
                    # Create transformer with activity mapper
                    activityparty_transformer = ActivityPartyTransformer(activity_mapper=activity_mapper)
                    activityparty_rels = activityparty_transformer.transform_activityparty_records(activityparty_records)
                    all_relationships.extend(activityparty_rels)
                    logger.info(f"Generated {len(activityparty_rels)} activity-participant relationships")

                    # Log mapping stats
                    stats_dict = activity_mapper.get_stats()
                    logger.info(f"Activity mapping stats: {stats_dict['total_mapped']} activities mapped "
                               f"({stats_dict['email_count']} emails, {stats_dict['phonecall_count']} calls, "
                               f"{stats_dict['appointment_count']} appointments)")

                # Load all relationships
                if all_relationships:
                    logger.info(f"Loading {len(all_relationships)} total relationships into Neo4j...")
                    # Load relationships in batches
                    for i in range(0, len(all_relationships), self.connection_manager.config.batch_size):
                        batch = all_relationships[i:i + self.connection_manager.config.batch_size]
                        rel_result = self.relationship_loader.load_relationships_from_records(batch, "D365_RELATIONSHIPS")

                        if rel_result:
                            stats.total_relationships_loaded += rel_result.stats.successful_loads

                    logger.success(f"Loaded {stats.total_relationships_loaded} relationships")
                else:
                    logger.info("No relationships to load")

            except Exception as e:
                logger.error(f"Error during relationship loading: {e}")
                stats.errors.append(f"Relationship loading error: {str(e)}")

            end_time = time.time()
            stats.loading_time_seconds = end_time - start_time

            # Apply ontology super-labels to all entities (D365 and enriched)
            logger.info("🏷️  Applying ontology super-labels to all entities...")
            super_label_stats = self._apply_ontology_super_labels()
            logger.success(
                f"✅ Applied super-labels: "
                f"{super_label_stats.get('business_entities', 0)} BusinessEntity, "
                f"{super_label_stats.get('person_entities', 0)} PersonEntity"
            )

            logger.success(f"Completed file-based loading: {stats.successful_entities}/{stats.total_entities} entities, "
                          f"{stats.total_nodes_loaded} nodes loaded, {stats.total_relationships_loaded} relationships loaded")

        except Exception as e:
            error_msg = f"Critical error during file-based loading: {str(e)}"
            stats.errors.append(error_msg)
            logger.error(error_msg)

        return CompleteLoadingResult(
            stats=stats,
            entity_results=entity_results,
            metadata={
                'loading_start_time': datetime.fromtimestamp(start_time).isoformat(),
                'loading_end_time': datetime.now().isoformat(),
                'data_directory': str(data_directory),
                'loading_mode': 'file_based'
            }
        )

    def _read_nodes_from_file(self, file_path: Path) -> List[Dict[str, Any]]:
        """Read node data from a file (JSON/JSONL/Parquet)"""
        import json

        nodes = []
        file_suffix = file_path.suffix.lower()

        try:
            if file_suffix == '.jsonl':
                with open(file_path, 'r', encoding='utf-8') as f:
                    for line in f:
                        if line.strip():
                            nodes.append(json.loads(line))
            elif file_suffix == '.json':
                with open(file_path, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    if isinstance(data, list):
                        nodes = data
                    else:
                        nodes = [data]
            elif file_suffix == '.parquet':
                try:
                    import pandas as pd
                    df = pd.read_parquet(file_path)
                    nodes = df.to_dict('records')
                except ImportError:
                    logger.warning(f"Pandas not available, cannot read parquet file: {file_path}")
            else:
                logger.warning(f"Unsupported file format: {file_suffix}")

        except Exception as e:
            logger.error(f"Error reading nodes from {file_path}: {e}")

        return nodes

    async def _enrich_activities_from_files(
        self,
        activity_files: List[Path],
        entity_type: str,
        text_field: str = 'description',
        sample_limit: Optional[int] = None
    ) -> Dict[str, Any]:
        """
        Generic method to enrich activity entities (PhoneCall, Appointment, Email) by extracting entities from text

        Args:
            activity_files: List of activity data files
            entity_type: Type of entity ('phonecall', 'appointment', 'email', 'annotation')
            text_field: Name of the text field to extract from ('description', 'notetext', etc.)
            sample_limit: Optional limit on number of records to process

        Returns:
            Dictionary with enrichment statistics
        """
        import time as time_module

        enrichment_start = time_module.time()

        try:
            from src.extractors.annotation_kg_builder import AnnotationKGBuilder
        except ImportError as e:
            logger.error(f"Cannot import AnnotationKGBuilder: {e}")
            logger.error("Install required packages: pip install neo4j-graphrag openai")
            return None

        # Read all records
        all_records = []
        for file_path in activity_files:
            records = self._read_nodes_from_file(file_path)
            all_records.extend(records)

        if not all_records:
            logger.warning(f"No {entity_type} records found to enrich")
            return None

        logger.info(f"Found {len(all_records)} {entity_type} records")

        # Apply sample limit if specified
        if sample_limit and sample_limit < len(all_records):
            logger.info(f"Sampling {sample_limit} {entity_type} records for enrichment")
            import random
            all_records = random.sample(all_records, sample_limit)

        # Filter records with text content
        records_with_text = [
            r for r in all_records
            if r.get(text_field) and len(r.get(text_field, '').strip()) > 50
        ]

        if not records_with_text:
            logger.warning(f"No {entity_type} records with sufficient text content found")
            return {
                'records_processed': 0,
                'records_skipped': len(all_records),
                'entities_extracted': 0,
                'relationships_extracted': 0,
                'enrichment_time_seconds': time_module.time() - enrichment_start
            }

        logger.info(f"Processing {len(records_with_text)} {entity_type} records with text content")

        # Initialize AnnotationKGBuilder with Neo4j driver
        try:
            builder = AnnotationKGBuilder(neo4j_driver=self.connection_manager.driver)
            logger.info("AnnotationKGBuilder initialized successfully")
        except Exception as e:
            logger.error(f"Failed to initialize AnnotationKGBuilder: {e}")
            return None

        # Extract entities and relationships
        batch_size = 10
        for i in range(0, len(records_with_text), batch_size):
            batch = records_with_text[i:i+batch_size]
            logger.info(f"Processing batch {i//batch_size + 1}/{(len(records_with_text) + batch_size - 1)//batch_size}...")

            try:
                for record in batch:
                    if entity_type == 'annotation':
                        await builder.extract_from_annotation(
                            annotation_id=record.get('annotationid', ''),
                            notetext=record.get('notetext', ''),
                            subject=record.get('subject'),
                            parent_entity_type=record.get('_objectid_value@entitytype'),
                            parent_entity_name=record.get('_objectid_value@name'),
                            created_on=record.get('createdon')
                        )
                    else:
                        # PhoneCall, Appointment, Email
                        await builder.extract_from_activity(
                            activity_id=record.get('activityid', ''),
                            activity_type=entity_type.capitalize(),
                            text_content=record.get(text_field, ''),
                            subject=record.get('subject'),
                            regarding_entity_type=record.get('_regardingobjectid_value@entitytype'),
                            regarding_entity_name=record.get('_regardingobjectid_value@name'),
                            created_on=record.get('createdon')
                        )
            except Exception as e:
                logger.error(f"Error processing batch: {e}")
                logger.exception("Full traceback:")
                continue

        # Get statistics from builder
        builder_stats = builder.get_statistics()
        logger.info(
            f"Extraction complete: {builder_stats.get('entities_extracted', 0)} entities "
            f"written directly to Neo4j by pipeline"
        )

        entities_loaded = builder_stats.get('entities_extracted', 0)
        relationships_loaded = builder_stats.get('relationships_extracted', 0)

        # Apply ontology super-labels
        logger.info("🏷️  Applying ontology super-labels to enriched entities...")
        super_label_stats = self._apply_ontology_super_labels()
        logger.success(
            f"✅ Applied super-labels: "
            f"{super_label_stats.get('business_entities', 0)} BusinessEntity, "
            f"{super_label_stats.get('person_entities', 0)} PersonEntity"
        )

        enrichment_time = time_module.time() - enrichment_start

        return {
            'records_processed': builder_stats.get('annotations_processed', 0),
            'records_skipped': builder_stats.get('annotations_skipped', 0),
            'entities_extracted': builder_stats.get('entities_extracted', 0),
            'relationships_extracted': builder_stats.get('relationships_extracted', 0),
            'entities_loaded': entities_loaded,
            'relationships_loaded': relationships_loaded,
            'enrichment_time_seconds': enrichment_time
        }

    async def _enrich_annotations_from_files(
        self,
        annotation_files: List[Path],
        sample_limit: Optional[int] = None
    ) -> Dict[str, Any]:
        """
        Enrich annotations by extracting entities from text using LLMs
        (Wrapper around generic _enrich_activities_from_files)

        Args:
            annotation_files: List of annotation data files
            sample_limit: Optional limit on number of annotations to process

        Returns:
            Dictionary with enrichment statistics
        """
        return await self._enrich_activities_from_files(
            activity_files=annotation_files,
            entity_type='annotation',
            text_field='notetext',
            sample_limit=sample_limit
        )

    def _load_extracted_entities(self, entities: List[Any]) -> int:
        """Load extracted entities to Neo4j"""
        loaded_count = 0

        for entity in entities:
            try:
                entity_dict = entity.to_dict()

                # Create Cypher query for extracted entity
                query = """
                MERGE (e:ExtractedEntity {id: $id})
                SET e.entity_type = $entity_type,
                    e.name = $name,
                    e.properties = $properties,
                    e.confidence_score = $confidence_score,
                    e.text_snippet = $text_snippet,
                    e.source_annotation_id = $source_annotation_id,
                    e.extraction_date = $extraction_date,
                    e.merged_count = $merged_count,
                    e.mention_count = $mention_count

                // Link to source annotation
                WITH e
                MATCH (a:Annotation {annotationid: $source_annotation_id})
                MERGE (e)-[:EXTRACTED_FROM]->(a)
                """

                self.connection_manager.execute_write_query(query, entity_dict)
                loaded_count += 1

            except Exception as e:
                logger.warning(f"Failed to load entity {entity.id}: {e}")

        return loaded_count

    def _load_extracted_relationships(self, relationships: List[Any]) -> int:
        """Load extracted relationships to Neo4j"""
        loaded_count = 0

        for rel in relationships:
            try:
                rel_dict = rel.to_dict()

                # Create Cypher query for extracted relationship
                query = """
                MATCH (from:ExtractedEntity {id: $from_entity_id})
                MATCH (to:ExtractedEntity {id: $to_entity_id})
                CALL apoc.create.relationship(
                    from,
                    $relationship_type,
                    {
                        id: $id,
                        properties: $properties,
                        confidence_score: $confidence_score,
                        source_annotation_id: $source_annotation_id,
                        extraction_date: $extraction_date
                    },
                    to
                ) YIELD rel
                RETURN rel
                """

                self.connection_manager.execute_write_query(query, rel_dict)
                loaded_count += 1

            except Exception as e:
                logger.warning(f"Failed to load relationship {rel.id}: {e}")

        return loaded_count

    def _apply_ontology_super_labels(self) -> Dict[str, int]:
        """
        Apply ontology super-labels to both enriched and D365 entities

        LLM-extracted entities:
        - Adds BusinessEntity label to Company nodes
        - Adds PersonEntity label to Person nodes

        D365 entities:
        - Adds BusinessEntity label to Account nodes
        - Adds PersonEntity label to Contact nodes

        Returns:
            Dictionary with counts of labels applied
        """
        stats = {
            'business_entities': 0,
            'person_entities': 0,
            'products': 0,
            'technologies': 0,
            'locations': 0
        }

        try:
            # Apply BusinessEntity super-label to Company nodes (LLM)
            company_query = """
            MATCH (n:Company)
            WHERE NOT n:BusinessEntity
            SET n:BusinessEntity, n.source = COALESCE(n.source, 'LLM')
            RETURN count(n) as count
            """
            result = self.connection_manager.execute_write_query(company_query, return_data=True)
            if result and 'data' in result and result['data']:
                company_count = result['data'][0].get('count', 0)
                stats['business_entities'] += company_count
                if company_count > 0:
                    logger.debug(f"Applied BusinessEntity label to {company_count} Company nodes")

            # Apply BusinessEntity super-label to Account nodes (D365)
            account_query = """
            MATCH (n:Account)
            WHERE NOT n:BusinessEntity
            SET n:BusinessEntity, n.source = COALESCE(n.source, 'D365')
            RETURN count(n) as count
            """
            result = self.connection_manager.execute_write_query(account_query, return_data=True)
            if result and 'data' in result and result['data']:
                account_count = result['data'][0].get('count', 0)
                stats['business_entities'] += account_count
                if account_count > 0:
                    logger.debug(f"Applied BusinessEntity label to {account_count} Account nodes")

            # Apply PersonEntity super-label to Person nodes (LLM)
            person_query = """
            MATCH (n:Person)
            WHERE NOT n:PersonEntity
            SET n:PersonEntity, n.source = COALESCE(n.source, 'LLM')
            RETURN count(n) as count
            """
            result = self.connection_manager.execute_write_query(person_query, return_data=True)
            if result and 'data' in result and result['data']:
                person_count = result['data'][0].get('count', 0)
                stats['person_entities'] += person_count
                if person_count > 0:
                    logger.debug(f"Applied PersonEntity label to {person_count} Person nodes")

            # Apply PersonEntity super-label to Contact nodes (D365)
            contact_query = """
            MATCH (n:Contact)
            WHERE NOT n:PersonEntity
            SET n:PersonEntity, n.source = COALESCE(n.source, 'D365')
            RETURN count(n) as count
            """
            result = self.connection_manager.execute_write_query(contact_query, return_data=True)
            if result and 'data' in result and result['data']:
                contact_count = result['data'][0].get('count', 0)
                stats['person_entities'] += contact_count
                if contact_count > 0:
                    logger.debug(f"Applied PersonEntity label to {contact_count} Contact nodes")

            # Apply super-labels to other entity types (optional)
            # Product, Technology, Location can also have super-labels if needed

            logger.debug(f"Total ontology super-labels applied: {stats}")

        except Exception as e:
            logger.warning(f"Failed to apply ontology super-labels: {e}")
            logger.debug(f"Error details: {e}", exc_info=True)

        return stats

    def get_graph_stats(self) -> Dict[str, Any]:
        """Get current graph statistics"""
        try:
            stats_query = """
            CALL apoc.meta.stats() YIELD labels, relTypes, relTypesCount
            RETURN labels, relTypes, relTypesCount
            """

            # Fallback query if APOC not available
            fallback_query = """
            MATCH (n)
            RETURN count(n) as total_nodes,
                   count(DISTINCT labels(n)) as label_count
            """

            try:
                result = self.connection_manager.execute_query(stats_query)
                if result:
                    return {
                        'node_labels': result[0].get('labels', {}),
                        'relationship_types': result[0].get('relTypes', {}),
                        'total_relationships': sum(result[0].get('relTypesCount', {}).values())
                    }
            except Exception:
                # Use fallback
                result = self.connection_manager.execute_query(fallback_query)
                if result:
                    return {
                        'total_nodes': result[0]['total_nodes'],
                        'label_count': result[0]['label_count']
                    }

            return {'error': 'Could not retrieve graph statistics'}

        except Exception as e:
            logger.error(f"Failed to get graph statistics: {e}")
            return {'error': str(e)}

    def clear_graph(self, confirm: bool = False) -> Dict[str, Any]:
        """
        Clear all data from the graph (for testing purposes)

        Args:
            confirm: Must be True to proceed with deletion

        Returns:
            Deletion summary
        """
        if not confirm:
            return {'error': 'Deletion not confirmed. Set confirm=True to proceed.'}

        logger.warning("Clearing entire graph database")

        try:
            # Delete all relationships first
            rel_query = "MATCH ()-[r]->() DELETE r RETURN count(r) as deleted_relationships"
            rel_result = self.connection_manager.execute_write_query(rel_query)

            # Delete all nodes
            node_query = "MATCH (n) DELETE n RETURN count(n) as deleted_nodes"
            node_result = self.connection_manager.execute_write_query(node_query)

            summary = {
                'deleted_relationships': rel_result.get('relationships_deleted', 0),
                'deleted_nodes': node_result.get('nodes_deleted', 0),
                'success': True
            }

            logger.success(f"Graph cleared: {summary['deleted_nodes']} nodes, {summary['deleted_relationships']} relationships deleted")
            return summary

        except Exception as e:
            error_msg = f"Failed to clear graph: {str(e)}"
            logger.error(error_msg)
            return {'success': False, 'error': error_msg}

    async def __aenter__(self):
        """Async context manager entry"""
        await self.connect()
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Async context manager exit"""
        await self.disconnect()