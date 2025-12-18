"""
Neo4j Relationship Loader

This module handles loading of D365 relationships as edges in Neo4j,
with support for polymorphic relationships, batch operations, and comprehensive error handling.
"""

from typing import Dict, List, Any, Optional, Tuple, Set
from dataclasses import dataclass, field
from datetime import datetime
import time
from loguru import logger

from .neo4j_connection import Neo4jConnectionManager
from ..transformers.relationship_builder import RelationshipRecord


@dataclass
class RelationshipLoadingStats:
    """Statistics for relationship loading operations"""
    total_relationships_processed: int = 0
    successful_loads: int = 0
    failed_loads: int = 0
    duplicate_relationships: int = 0
    missing_nodes: int = 0
    validation_errors: int = 0
    total_batches: int = 0
    failed_batches: int = 0
    loading_time_seconds: float = 0.0
    relationships_per_second: float = 0.0
    errors: List[str] = field(default_factory=list)


@dataclass
class RelationshipLoadingResult:
    """Result of relationship loading operation"""
    relationship_type: str
    stats: RelationshipLoadingStats
    loaded_relationship_ids: Set[str]
    failed_relationship_ids: Set[str]
    metadata: Dict[str, Any]


class RelationshipLoader:
    """
    Loads D365 relationships as Neo4j edges with support for polymorphic relationships,
    batch processing, and comprehensive error handling.
    """

    def __init__(self, connection_manager: Neo4jConnectionManager):
        """Initialize relationship loader with connection manager"""
        self.connection_manager = connection_manager
        self.batch_size = connection_manager.config.batch_size

        # Mapping of D365 entity types to Neo4j node labels
        self.entity_to_label_mapping = {
            'account': 'Account',
            'contact': 'Contact',
            'lead': 'Lead',
            'opportunity': 'Opportunity',
            'salesorder': 'Order',
            'invoice': 'Invoice',
            'email': 'Email',
            'phonecall': 'PhoneCall',
            'appointment': 'Appointment',
            'annotation': 'Note',
            'activityparty': 'ActivityParty',
            # Additional D365 entity types that may appear in relationships
            'activitypointer': 'Activity',
            'systemuser': 'SystemUser',
            'incident': 'Case',
            'campaign': 'Campaign',
            'equipment': 'Equipment',
            'quote': 'Quote'
        }

        # Common D365 polymorphic relationship patterns
        self.polymorphic_patterns = {
            'regardingobjectid': {
                'description': 'Activity relationships (emails, calls, appointments)',
                'supported_targets': ['account', 'contact', 'lead', 'opportunity']
            },
            'customerid': {
                'description': 'Customer relationships (opportunities, orders, invoices)',
                'supported_targets': ['account', 'contact']
            },
            'objectid': {
                'description': 'Note/annotation relationships',
                'supported_targets': ['account', 'contact', 'lead', 'opportunity', 'salesorder', 'invoice']
            },
            'parentcustomerid': {
                'description': 'Parent customer relationships',
                'supported_targets': ['account', 'contact']
            }
        }

    def load_relationships_from_records(self, relationships: List[RelationshipRecord],
                                      relationship_type: str) -> RelationshipLoadingResult:
        """
        Load relationships from relationship records

        Args:
            relationships: List of relationship records
            relationship_type: Type of relationship (e.g., 'WORKS_FOR', 'HAS_OPPORTUNITY')

        Returns:
            Relationship loading result with statistics
        """
        start_time = time.time()
        stats = RelationshipLoadingStats()
        loaded_relationship_ids = set()
        failed_relationship_ids = set()

        logger.info(f"Loading {len(relationships)} {relationship_type} relationships")

        try:
            # Process relationships in batches
            for i in range(0, len(relationships), self.batch_size):
                batch = relationships[i:i + self.batch_size]
                stats.total_batches += 1

                try:
                    batch_result = self._load_relationship_batch(relationship_type, batch)

                    stats.total_relationships_processed += len(batch)
                    stats.successful_loads += batch_result['successful_loads']
                    stats.failed_loads += batch_result['failed_loads']
                    stats.duplicate_relationships += batch_result['duplicate_relationships']
                    stats.missing_nodes += batch_result['missing_nodes']
                    stats.validation_errors += batch_result['validation_errors']

                    loaded_relationship_ids.update(batch_result['loaded_relationship_ids'])
                    failed_relationship_ids.update(batch_result['failed_relationship_ids'])

                    if batch_result['errors']:
                        stats.errors.extend(batch_result['errors'])

                    logger.info(f"Processed batch {stats.total_batches}: {batch_result['successful_loads']}/{len(batch)} relationships loaded")

                except Exception as e:
                    stats.failed_batches += 1
                    error_msg = f"Batch {stats.total_batches} failed: {str(e)}"
                    stats.errors.append(error_msg)
                    logger.error(error_msg)

                    # Add all batch relationships to failed set
                    for rel in batch:
                        rel_id = f"{rel.from_id}_{relationship_type}_{rel.to_id}"
                        failed_relationship_ids.add(rel_id)

            # Calculate performance metrics
            end_time = time.time()
            stats.loading_time_seconds = end_time - start_time

            if stats.loading_time_seconds > 0:
                stats.relationships_per_second = stats.successful_loads / stats.loading_time_seconds

            logger.success(f"Completed loading {relationship_type} relationships: {stats.successful_loads}/{stats.total_relationships_processed} successful")

        except Exception as e:
            error_msg = f"Critical error during relationship loading: {str(e)}"
            stats.errors.append(error_msg)
            logger.error(error_msg)

        return RelationshipLoadingResult(
            relationship_type=relationship_type,
            stats=stats,
            loaded_relationship_ids=loaded_relationship_ids,
            failed_relationship_ids=failed_relationship_ids,
            metadata={
                'batch_size': self.batch_size,
                'total_batches': stats.total_batches,
                'loading_start_time': datetime.fromtimestamp(start_time).isoformat(),
                'loading_end_time': datetime.now().isoformat()
            }
        )

    def _load_relationship_batch(self, relationship_type: str,
                               relationships: List[RelationshipRecord]) -> Dict[str, Any]:
        """
        Load a batch of relationships with MERGE operation for idempotency

        Args:
            relationship_type: Type of relationship
            relationships: List of relationship records

        Returns:
            Batch loading results
        """
        successful_loads = 0
        failed_loads = 0
        duplicate_relationships = 0
        missing_nodes = 0
        validation_errors = 0
        loaded_relationship_ids = set()
        failed_relationship_ids = set()
        errors = []

        # Validate relationships before loading
        valid_relationships = []
        for rel in relationships:
            validation_result = self._validate_relationship(rel, relationship_type)
            if validation_result['is_valid']:
                valid_relationships.append(rel)
            else:
                validation_errors += 1
                failed_loads += 1
                errors.extend(validation_result['errors'])
                rel_id = f"{rel.from_id}_{relationship_type}_{rel.to_id}"
                failed_relationship_ids.add(rel_id)

        if not valid_relationships:
            return {
                'successful_loads': successful_loads,
                'failed_loads': failed_loads,
                'duplicate_relationships': duplicate_relationships,
                'missing_nodes': missing_nodes,
                'validation_errors': validation_errors,
                'loaded_relationship_ids': loaded_relationship_ids,
                'failed_relationship_ids': failed_relationship_ids,
                'errors': errors
            }

        # Group relationships by pattern (polymorphic vs direct)
        direct_relationships = []
        polymorphic_relationships = []

        for rel in valid_relationships:
            if self._is_polymorphic_relationship(rel):
                polymorphic_relationships.append(rel)
            else:
                direct_relationships.append(rel)

        # Load direct relationships
        if direct_relationships:
            direct_result = self._load_direct_relationships(relationship_type, direct_relationships)
            successful_loads += direct_result['successful_loads']
            failed_loads += direct_result['failed_loads']
            duplicate_relationships += direct_result['duplicate_relationships']
            missing_nodes += direct_result['missing_nodes']
            loaded_relationship_ids.update(direct_result['loaded_relationship_ids'])
            failed_relationship_ids.update(direct_result['failed_relationship_ids'])
            errors.extend(direct_result['errors'])

        # Load polymorphic relationships
        if polymorphic_relationships:
            poly_result = self._load_polymorphic_relationships(relationship_type, polymorphic_relationships)
            successful_loads += poly_result['successful_loads']
            failed_loads += poly_result['failed_loads']
            duplicate_relationships += poly_result['duplicate_relationships']
            missing_nodes += poly_result['missing_nodes']
            loaded_relationship_ids.update(poly_result['loaded_relationship_ids'])
            failed_relationship_ids.update(poly_result['failed_relationship_ids'])
            errors.extend(poly_result['errors'])

        return {
            'successful_loads': successful_loads,
            'failed_loads': failed_loads,
            'duplicate_relationships': duplicate_relationships,
            'missing_nodes': missing_nodes,
            'validation_errors': validation_errors,
            'loaded_relationship_ids': loaded_relationship_ids,
            'failed_relationship_ids': failed_relationship_ids,
            'errors': errors
        }

    def _load_direct_relationships(self, relationship_type: str,
                                 relationships: List[RelationshipRecord]) -> Dict[str, Any]:
        """Load direct (non-polymorphic) relationships"""
        try:
            # Build relationship data for UNWIND
            rel_data = []
            for rel in relationships:
                from_label = self.entity_to_label_mapping.get(rel.from_entity_type, rel.from_entity_type.title())
                to_label = self.entity_to_label_mapping.get(rel.to_entity_type, rel.to_entity_type.title())

                # Use individual relationship type if specified, otherwise use batch type
                rel_type = rel.relationship_type if rel.relationship_type else relationship_type

                rel_data.append({
                    'from_id': str(rel.from_id),
                    'to_id': str(rel.to_id),
                    'from_label': from_label,
                    'to_label': to_label,
                    'relationship_type': rel_type,
                    'properties': rel.properties or {}
                })

            # Use UNWIND with dynamic labels and relationship types
            cypher_query = """
            UNWIND $relationships AS relData
            CALL {
                WITH relData
                CALL apoc.cypher.doIt(
                    'MATCH (from:' + relData.from_label + ' {id: $from_id}) ' +
                    'MATCH (to:' + relData.to_label + ' {id: $to_id}) ' +
                    'MERGE (from)-[r:' + relData.relationship_type + ']->(to) ' +
                    'SET r += $properties, r.created_at = datetime(), r.etl_batch_id = $batch_id ' +
                    'RETURN count(r) as rels_created',
                    {from_id: relData.from_id, to_id: relData.to_id,
                      properties: relData.properties, batch_id: $batch_id}
                ) YIELD value
                RETURN value.rels_created as created
            }
            RETURN sum(created) as total_created
            """

            # Fallback query if APOC is not available
            # Note: This requires Neo4j 4.4+ for dynamic relationship types
            fallback_query = """
            UNWIND $relationships AS relData
            CALL {
                WITH relData
                MATCH (from {id: relData.from_id})
                MATCH (to {id: relData.to_id})
                WHERE relData.from_label IN labels(from) AND relData.to_label IN labels(to)
                CALL apoc.create.relationship(from, relData.relationship_type, relData.properties, to) YIELD rel
                SET rel.created_at = datetime(),
                    rel.etl_batch_id = $batch_id
                RETURN count(rel) as created
            }
            RETURN sum(created) as relationships_created
            """

            parameters = {
                'relationships': rel_data,
                'batch_id': f"batch_{int(time.time())}"
            }

            try:
                # Try APOC version first
                result = self.connection_manager.execute_write_query(cypher_query, parameters)
                created_count = result.get('total_created', 0) or len(rel_data)
            except Exception:
                # Fall back to simpler query
                logger.debug("APOC not available, using fallback query")
                result = self.connection_manager.execute_write_query(fallback_query, parameters)
                created_count = result.get('relationships_created', 0)

            # Generate result IDs
            loaded_ids = set()
            for rel in relationships:
                rel_id = f"{rel.from_id}_{relationship_type}_{rel.to_id}"
                loaded_ids.add(rel_id)

            return {
                'successful_loads': created_count,
                'failed_loads': len(relationships) - created_count,
                'duplicate_relationships': 0,  # MERGE handles duplicates
                'missing_nodes': 0,  # Will be caught by MATCH
                'loaded_relationship_ids': loaded_ids,
                'failed_relationship_ids': set(),
                'errors': []
            }

        except Exception as e:
            error_msg = f"Failed to load direct relationships: {str(e)}"
            failed_ids = {f"{rel.from_id}_{relationship_type}_{rel.to_id}" for rel in relationships}
            return {
                'successful_loads': 0,
                'failed_loads': len(relationships),
                'duplicate_relationships': 0,
                'missing_nodes': 0,
                'loaded_relationship_ids': set(),
                'failed_relationship_ids': failed_ids,
                'errors': [error_msg]
            }

    def _load_polymorphic_relationships(self, relationship_type: str,
                                      relationships: List[RelationshipRecord]) -> Dict[str, Any]:
        """Load polymorphic relationships that can connect to multiple node types"""
        successful_loads = 0
        failed_loads = 0
        loaded_ids = set()
        failed_ids = set()
        errors = []

        # Process each polymorphic relationship individually for better error handling
        for rel in relationships:
            try:
                # Use individual relationship type if specified, otherwise use batch type
                rel_type = rel.relationship_type if rel.relationship_type else relationship_type

                # Determine target node type dynamically
                target_query = """
                MATCH (target {id: $target_id})
                RETURN labels(target) as target_labels
                """

                target_result = self.connection_manager.execute_query(
                    target_query, {'target_id': str(rel.to_id)}
                )

                if not target_result:
                    failed_loads += 1
                    error_msg = f"Target node not found for polymorphic relationship: {rel.to_id}"
                    errors.append(error_msg)
                    failed_ids.add(f"{rel.from_id}_{rel_type}_{rel.to_id}")
                    continue

                target_labels = target_result[0]['target_labels']
                from_label = self.entity_to_label_mapping.get(rel.from_entity_type, rel.from_entity_type.title())

                # Create the relationship with dynamic type
                rel_query = f"""
                MATCH (from:{from_label} {{id: $from_id}})
                MATCH (to {{id: $to_id}})
                WHERE $target_labels = labels(to)
                MERGE (from)-[r:{rel_type}]->(to)
                SET r += $properties,
                    r.created_at = datetime(),
                    r.etl_batch_id = $batch_id,
                    r.target_type = $target_labels[0]
                RETURN count(r) as created
                """

                rel_result = self.connection_manager.execute_write_query(rel_query, {
                    'from_id': str(rel.from_id),
                    'to_id': str(rel.to_id),
                    'target_labels': target_labels,
                    'properties': rel.properties or {},
                    'batch_id': f"batch_{int(time.time())}"
                })

                if rel_result.get('relationships_created', 0) > 0:
                    successful_loads += 1
                    loaded_ids.add(f"{rel.from_id}_{rel_type}_{rel.to_id}")
                else:
                    failed_loads += 1
                    failed_ids.add(f"{rel.from_id}_{rel_type}_{rel.to_id}")

            except Exception as e:
                failed_loads += 1
                error_msg = f"Failed to load polymorphic relationship {rel.from_id}->{rel.to_id}: {str(e)}"
                errors.append(error_msg)
                failed_ids.add(f"{rel.from_id}_{relationship_type}_{rel.to_id}")

        return {
            'successful_loads': successful_loads,
            'failed_loads': failed_loads,
            'duplicate_relationships': 0,
            'missing_nodes': 0,
            'loaded_relationship_ids': loaded_ids,
            'failed_relationship_ids': failed_ids,
            'errors': errors
        }

    def _validate_relationship(self, relationship: RelationshipRecord, relationship_type: str) -> Dict[str, Any]:
        """Validate relationship data before loading"""
        errors = []
        is_valid = True

        # Check required fields
        if not relationship.from_id:
            errors.append(f"{relationship_type} relationship missing from_id")
            is_valid = False

        if not relationship.to_id:
            errors.append(f"{relationship_type} relationship missing to_id")
            is_valid = False

        # Check for self-referencing relationships (usually invalid)
        if relationship.from_id == relationship.to_id:
            errors.append(f"{relationship_type} relationship is self-referencing: {relationship.from_id}")
            is_valid = False

        # Validate entity types
        if relationship.from_entity_type and relationship.from_entity_type not in self.entity_to_label_mapping:
            logger.warning(f"Unknown from_entity_type: {relationship.from_entity_type}")

        if relationship.to_entity_type and relationship.to_entity_type not in self.entity_to_label_mapping:
            logger.warning(f"Unknown to_entity_type: {relationship.to_entity_type}")

        return {
            'is_valid': is_valid,
            'errors': errors
        }

    def _is_polymorphic_relationship(self, relationship: RelationshipRecord) -> bool:
        """Check if relationship is polymorphic based on patterns"""
        # Check if target entity type is unknown or multiple types possible
        return (
            not relationship.to_entity_type or
            relationship.to_entity_type == '*' or
            relationship.field_name in self.polymorphic_patterns
        )

    def get_relationship_count(self, relationship_type: str) -> int:
        """Get the count of relationships of the specified type"""
        try:
            query = f"MATCH ()-[r:{relationship_type}]->() RETURN count(r) as rel_count"
            result = self.connection_manager.execute_query(query)
            return result[0]['rel_count'] if result else 0
        except Exception as e:
            logger.error(f"Failed to get relationship count for {relationship_type}: {e}")
            return 0

    def delete_all_relationships(self, relationship_type: str, batch_size: Optional[int] = None) -> Dict[str, Any]:
        """Delete all relationships of the specified type (for testing/cleanup)"""
        batch_size = batch_size or self.batch_size
        total_deleted = 0

        logger.warning(f"Deleting all {relationship_type} relationships in batches of {batch_size}")

        try:
            while True:
                query = f"""
                MATCH ()-[r:{relationship_type}]->()
                WITH r LIMIT {batch_size}
                DELETE r
                RETURN count(r) as deleted_count
                """

                result = self.connection_manager.execute_write_query(query)
                deleted_count = result.get('relationships_deleted', 0)
                total_deleted += deleted_count

                if deleted_count == 0:
                    break

                logger.info(f"Deleted {deleted_count} {relationship_type} relationships (total: {total_deleted})")

            logger.success(f"Completed deletion of {total_deleted} {relationship_type} relationships")
            return {'total_deleted': total_deleted, 'success': True}

        except Exception as e:
            error_msg = f"Failed to delete {relationship_type} relationships: {str(e)}"
            logger.error(error_msg)
            return {'total_deleted': total_deleted, 'success': False, 'error': error_msg}