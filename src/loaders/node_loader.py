"""
Neo4j Node Loader

This module handles loading of D365 entities as nodes into Neo4j,
with support for batch operations, data validation, and comprehensive error handling.
"""

from typing import Dict, List, Any, Optional, Tuple, Set
from dataclasses import dataclass, field
from datetime import datetime
import json
from pathlib import Path
from loguru import logger
import time

from .neo4j_connection import Neo4jConnectionManager
from ..transformers.graph_transformer import TransformationResult


@dataclass
class NodeLoadingStats:
    """Statistics for node loading operations"""
    total_nodes_processed: int = 0
    successful_loads: int = 0
    failed_loads: int = 0
    duplicate_nodes: int = 0
    validation_errors: int = 0
    total_batches: int = 0
    failed_batches: int = 0
    loading_time_seconds: float = 0.0
    nodes_per_second: float = 0.0
    errors: List[str] = field(default_factory=list)


@dataclass
class NodeLoadingResult:
    """Result of node loading operation"""
    entity_name: str
    node_label: str
    stats: NodeLoadingStats
    loaded_node_ids: Set[str]
    failed_node_ids: Set[str]
    metadata: Dict[str, Any]


class NodeLoader:
    """
    Loads D365 entities as Neo4j nodes with batch processing,
    duplicate detection, and comprehensive error handling.
    """

    def __init__(self, connection_manager: Neo4jConnectionManager):
        """Initialize node loader with connection manager"""
        self.connection_manager = connection_manager
        self.batch_size = connection_manager.config.batch_size
        self.supported_entities = {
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
            'activityparty': 'ActivityParty'
        }

        # Primary key field mapping for each entity
        self.primary_key_fields = {
            'account': 'accountid',
            'contact': 'contactid',
            'lead': 'leadid',
            'opportunity': 'opportunityid',
            'salesorder': 'salesorderid',
            'invoice': 'invoiceid',
            'email': 'activityid',
            'phonecall': 'activityid',
            'appointment': 'activityid',
            'annotation': 'annotationid',
            'activityparty': 'activitypartyid'
        }

    def load_nodes_from_transformation(self, transformation_result: TransformationResult) -> NodeLoadingResult:
        """
        Load nodes from transformation result

        Args:
            transformation_result: Result from graph transformation

        Returns:
            Node loading result with statistics
        """
        start_time = time.time()
        stats = NodeLoadingStats()
        loaded_node_ids = set()
        failed_node_ids = set()

        entity_name = transformation_result.entity_name
        node_label = self.supported_entities.get(entity_name, entity_name.title())
        nodes = transformation_result.nodes

        # Ensure nodes is a list (handle edge case where it might be a slice or other type)
        if not isinstance(nodes, list):
            if hasattr(nodes, '__iter__'):
                nodes = list(nodes)
            else:
                raise ValueError(f"Expected nodes to be a list, got {type(nodes)}: {nodes}")

        logger.info(f"Loading {len(nodes)} {node_label} nodes from {entity_name} transformation")

        try:
            # Process nodes in batches
            for i in range(0, len(nodes), self.batch_size):
                batch = nodes[i:i + self.batch_size]
                stats.total_batches += 1

                try:
                    batch_result = self._load_node_batch(node_label, batch)

                    stats.total_nodes_processed += len(batch)
                    stats.successful_loads += batch_result['successful_loads']
                    stats.failed_loads += batch_result['failed_loads']
                    stats.duplicate_nodes += batch_result['duplicate_nodes']
                    stats.validation_errors += batch_result['validation_errors']

                    loaded_node_ids.update(batch_result['loaded_node_ids'])
                    failed_node_ids.update(batch_result['failed_node_ids'])

                    if batch_result['errors']:
                        stats.errors.extend(batch_result['errors'])

                    logger.info(f"Processed batch {stats.total_batches}: {batch_result['successful_loads']}/{len(batch)} nodes loaded successfully")

                except Exception as e:
                    stats.failed_batches += 1
                    error_msg = f"Batch {stats.total_batches} failed: {str(e)}"
                    stats.errors.append(error_msg)
                    logger.error(error_msg)

                    # Add all batch nodes to failed set
                    for node in batch:
                        if node.get('id'):
                            failed_node_ids.add(str(node['id']))

            # Calculate performance metrics
            end_time = time.time()
            stats.loading_time_seconds = end_time - start_time

            if stats.loading_time_seconds > 0:
                stats.nodes_per_second = stats.successful_loads / stats.loading_time_seconds

            logger.success(f"Completed loading {node_label} nodes: {stats.successful_loads}/{stats.total_nodes_processed} successful")

        except Exception as e:
            error_msg = f"Critical error during node loading: {str(e)}"
            stats.errors.append(error_msg)
            logger.error(error_msg)

        return NodeLoadingResult(
            entity_name=entity_name,
            node_label=node_label,
            stats=stats,
            loaded_node_ids=loaded_node_ids,
            failed_node_ids=failed_node_ids,
            metadata={
                'batch_size': self.batch_size,
                'total_batches': stats.total_batches,
                'loading_start_time': datetime.fromtimestamp(start_time).isoformat(),
                'loading_end_time': datetime.now().isoformat()
            }
        )

    def _load_node_batch(self, node_label: str, nodes: List[Dict[str, Any]]) -> Dict[str, Any]:
        """
        Load a batch of nodes with MERGE operation for idempotency

        Args:
            node_label: Neo4j node label
            nodes: List of node dictionaries

        Returns:
            Batch loading results
        """
        successful_loads = 0
        failed_loads = 0
        duplicate_nodes = 0
        validation_errors = 0
        loaded_node_ids = set()
        failed_node_ids = set()
        errors = []

        # Map entity-specific primary keys to generic 'id' field and validate
        entity_name = node_label.lower()
        primary_key_field = self.primary_key_fields.get(entity_name, 'id')

        valid_nodes = []
        for node in nodes:
            # Create a copy of the node and map the primary key to 'id'
            node_copy = node.copy()
            if primary_key_field in node_copy and 'id' not in node_copy:
                node_copy['id'] = node_copy[primary_key_field]

            validation_result = self._validate_node(node_copy, node_label)
            if validation_result['is_valid']:
                valid_nodes.append(node_copy)
            else:
                validation_errors += 1
                failed_loads += 1
                errors.extend(validation_result['errors'])
                # Use the original primary key field for tracking failures
                primary_key_value = node.get(primary_key_field) or node.get('id')
                if primary_key_value:
                    failed_node_ids.add(str(primary_key_value))

        if not valid_nodes:
            return {
                'successful_loads': successful_loads,
                'failed_loads': failed_loads,
                'duplicate_nodes': duplicate_nodes,
                'validation_errors': validation_errors,
                'loaded_node_ids': loaded_node_ids,
                'failed_node_ids': failed_node_ids,
                'errors': errors
            }

        # Build UNWIND query for batch loading
        cypher_query, parameters = self._build_batch_node_query(node_label, valid_nodes)

        try:
            # Execute batch load with connection manager
            result = self.connection_manager.execute_write_query(cypher_query, parameters)

            # Analyze results
            nodes_created = result.get('nodes_created', 0)
            properties_set = result.get('properties_set', 0)

            # Calculate success metrics
            # If nodes_created == 0 but properties_set > 0, these were updates (duplicates)
            if nodes_created > 0:
                successful_loads = nodes_created
                for node in valid_nodes[:nodes_created]:
                    if node.get('id'):
                        loaded_node_ids.add(str(node['id']))

            if nodes_created == 0 and properties_set > 0:
                # All nodes were duplicates (updated)
                duplicate_nodes = len(valid_nodes)
                successful_loads = len(valid_nodes)  # Still count as successful
                for node in valid_nodes:
                    if node.get('id'):
                        loaded_node_ids.add(str(node['id']))

            logger.debug(f"Batch result: {nodes_created} created, {properties_set} properties set")

        except Exception as e:
            error_msg = f"Failed to execute batch node load: {str(e)}"
            errors.append(error_msg)
            failed_loads = len(valid_nodes)

            for node in valid_nodes:
                if node.get('id'):
                    failed_node_ids.add(str(node['id']))

        return {
            'successful_loads': successful_loads,
            'failed_loads': failed_loads,
            'duplicate_nodes': duplicate_nodes,
            'validation_errors': validation_errors,
            'loaded_node_ids': loaded_node_ids,
            'failed_node_ids': failed_node_ids,
            'errors': errors
        }

    def _validate_node(self, node: Dict[str, Any], node_label: str) -> Dict[str, Any]:
        """
        Validate node data before loading

        Args:
            node: Node dictionary
            node_label: Neo4j node label

        Returns:
            Validation result
        """
        errors = []
        is_valid = True

        # Check required fields
        if not node.get('id'):
            errors.append(f"{node_label} node missing required 'id' field")
            is_valid = False

        # Check for empty or null values in critical fields
        critical_fields = ['id']
        for field in critical_fields:
            value = node.get(field)
            if value is None or (isinstance(value, str) and value.strip() == ''):
                errors.append(f"{node_label} node has empty/null critical field: {field}")
                is_valid = False

        # Validate data types
        if 'id' in node and not isinstance(node['id'], (str, int)):
            errors.append(f"{node_label} node 'id' must be string or integer")
            is_valid = False

        # Check for oversized properties (Neo4j has limits)
        for key, value in node.items():
            if isinstance(value, str) and len(value) > 32000:  # Neo4j string property limit
                errors.append(f"{node_label} node property '{key}' exceeds maximum length (32KB)")
                is_valid = False

        return {
            'is_valid': is_valid,
            'errors': errors
        }

    def _build_batch_node_query(self, node_label: str, nodes: List[Dict[str, Any]]) -> Tuple[str, Dict[str, Any]]:
        """
        Build Cypher query for batch node loading using UNWIND

        Args:
            node_label: Neo4j node label
            nodes: List of node dictionaries

        Returns:
            Tuple of (cypher_query, parameters)
        """
        # Use UNWIND for efficient batch processing with MERGE for idempotency
        cypher_query = f"""
        UNWIND $nodes AS nodeData
        MERGE (n:{node_label} {{id: nodeData.id}})
        SET n += nodeData,
            n.loaded_at = datetime(),
            n.etl_batch_id = $batch_id
        RETURN count(n) as nodes_processed
        """

        parameters = {
            'nodes': nodes,
            'batch_id': f"batch_{int(time.time())}"
        }

        return cypher_query, parameters

    def load_nodes_from_file(self, file_path: Path, entity_name: str) -> NodeLoadingResult:
        """
        Load nodes directly from a file (JSON or Parquet)

        Args:
            file_path: Path to the data file
            entity_name: D365 entity name

        Returns:
            Node loading result
        """
        logger.info(f"Loading nodes from file: {file_path}")

        try:
            # Load data from file
            if file_path.suffix.lower() == '.json':
                with open(file_path, 'r') as f:
                    data = json.load(f)
            elif file_path.suffix.lower() == '.jsonl':
                data = []
                with open(file_path, 'r') as f:
                    for line in f:
                        line = line.strip()
                        if line:
                            data.append(json.loads(line))
            elif file_path.suffix.lower() == '.parquet':
                try:
                    import pandas as pd
                    df = pd.read_parquet(file_path)
                    data = df.to_dict('records')
                except ImportError:
                    raise ImportError("pandas and pyarrow required for parquet files")
            else:
                raise ValueError(f"Unsupported file format: {file_path.suffix}")

            # Create a mock transformation result
            from ..transformers.graph_transformer import TransformationResult
            from ..transformers.data_validator import DataQualityMetrics

            # Create quality metrics with default values
            quality_metrics = DataQualityMetrics(
                total_records=len(data),
                valid_records=len(data),
                invalid_records=0,
                completeness_score=100.0,
                accuracy_score=100.0,
                consistency_score=100.0,
                overall_quality_score=100.0,
                validation_results=[]
            )

            transformation_result = TransformationResult(
                entity_name=entity_name,
                total_records=len(data),
                successful_transformations=len(data),
                failed_transformations=0,
                nodes=data,
                relationships=[],
                data_quality_metrics=quality_metrics,
                transformation_metadata={'source_file': str(file_path)}
            )

            return self.load_nodes_from_transformation(transformation_result)

        except Exception as e:
            error_msg = f"Failed to load nodes from file {file_path}: {str(e)}"
            logger.error(error_msg)

            # Return empty result with error
            stats = NodeLoadingStats()
            stats.errors.append(error_msg)

            return NodeLoadingResult(
                entity_name=entity_name,
                node_label=self.supported_entities.get(entity_name, entity_name.title()),
                stats=stats,
                loaded_node_ids=set(),
                failed_node_ids=set(),
                metadata={'error': error_msg}
            )

    def get_node_count(self, node_label: str) -> int:
        """
        Get the count of nodes with the specified label

        Args:
            node_label: Neo4j node label

        Returns:
            Number of nodes
        """
        try:
            query = f"MATCH (n:{node_label}) RETURN count(n) as node_count"
            result = self.connection_manager.execute_query(query)
            return result[0]['node_count'] if result else 0
        except Exception as e:
            logger.error(f"Failed to get node count for {node_label}: {e}")
            return 0

    def delete_all_nodes(self, node_label: str, batch_size: Optional[int] = None) -> Dict[str, Any]:
        """
        Delete all nodes with the specified label (for testing/cleanup)

        Args:
            node_label: Neo4j node label
            batch_size: Batch size for deletion (default uses connection manager batch size)

        Returns:
            Deletion summary
        """
        batch_size = batch_size or self.batch_size
        total_deleted = 0

        logger.warning(f"Deleting all {node_label} nodes in batches of {batch_size}")

        try:
            while True:
                query = f"""
                MATCH (n:{node_label})
                WITH n LIMIT {batch_size}
                DELETE n
                RETURN count(n) as deleted_count
                """

                result = self.connection_manager.execute_write_query(query)
                deleted_count = result.get('nodes_deleted', 0)
                total_deleted += deleted_count

                if deleted_count == 0:
                    break

                logger.info(f"Deleted {deleted_count} {node_label} nodes (total: {total_deleted})")

            logger.success(f"Completed deletion of {total_deleted} {node_label} nodes")
            return {'total_deleted': total_deleted, 'success': True}

        except Exception as e:
            error_msg = f"Failed to delete {node_label} nodes: {str(e)}"
            logger.error(error_msg)
            return {'total_deleted': total_deleted, 'success': False, 'error': error_msg}