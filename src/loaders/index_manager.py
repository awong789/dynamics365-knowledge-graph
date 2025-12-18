"""
Neo4j Index Management

This module handles the creation and management of Neo4j indexes and constraints
for optimal query performance and data integrity.
"""

from typing import Dict, List, Any, Optional, Tuple
from dataclasses import dataclass, field
from datetime import datetime
import yaml
from pathlib import Path
import os
from loguru import logger
from dotenv import load_dotenv

from .neo4j_connection import Neo4jConnectionManager


@dataclass
class IndexDefinition:
    """Definition of a Neo4j index"""
    label: str
    property: str
    index_type: str = "btree"  # btree, fulltext, point, range
    name: Optional[str] = None


@dataclass
class ConstraintDefinition:
    """Definition of a Neo4j constraint"""
    label: str
    property: str
    constraint_type: str  # unique, existence, node_key
    name: Optional[str] = None


@dataclass
class IndexStats:
    """Statistics for index operations"""
    indexes_created: int = 0
    indexes_dropped: int = 0
    constraints_created: int = 0
    constraints_dropped: int = 0
    failed_operations: int = 0
    errors: List[str] = field(default_factory=list)


class IndexManager:
    """
    Manages Neo4j indexes and constraints for optimal performance
    and data integrity based on configuration.
    """

    def __init__(self, connection_manager: Neo4jConnectionManager):
        """Initialize index manager with connection manager"""
        self.connection_manager = connection_manager
        self.config = self._load_config()

    def _load_config(self) -> Dict[str, Any]:
        """Load configuration from config.yaml"""
        load_dotenv()

        config_path = Path("config.yaml")
        if not config_path.exists():
            raise FileNotFoundError("config.yaml not found")

        with open(config_path, 'r') as file:
            content = file.read()

        # Replace environment variables
        import re
        def replace_env_var(match):
            var_name = match.group(1)
            default_value = match.group(2) if match.group(2) else ""
            return os.getenv(var_name, default_value)

        content = re.sub(r'\$\{([^:}]+)(?::([^}]*))?\}', replace_env_var, content)
        return yaml.safe_load(content)

    def create_all_indexes(self) -> IndexStats:
        """Create all indexes defined in configuration"""
        stats = IndexStats()

        logger.info("Creating all indexes and constraints from configuration")

        # Create constraints FIRST (they automatically create indexes)
        # This prevents the "index already exists" error
        constraint_properties = set()  # Track which properties have constraints

        if 'neo4j' in self.config and 'constraints' in self.config['neo4j']:
            for constraint_config in self.config['neo4j']['constraints']:
                try:
                    constraint_def = ConstraintDefinition(
                        label=constraint_config['label'],
                        property=constraint_config['property'],
                        constraint_type=constraint_config['type'],
                        name=constraint_config.get('name')
                    )

                    result = self.create_constraint(constraint_def)
                    if result['success']:
                        stats.constraints_created += 1
                        # Track this property to skip creating redundant index
                        constraint_properties.add((constraint_config['label'], constraint_config['property']))
                    else:
                        stats.failed_operations += 1
                        stats.errors.append(f"Constraint creation failed: {result['error']}")

                except Exception as e:
                    stats.failed_operations += 1
                    error_msg = f"Failed to create constraint for {constraint_config}: {str(e)}"
                    stats.errors.append(error_msg)
                    logger.error(error_msg)

        # Create indexes (skip those that already have constraints)
        if 'neo4j' in self.config and 'indexes' in self.config['neo4j']:
            for index_config in self.config['neo4j']['indexes']:
                try:
                    # Skip if this property already has a constraint
                    if (index_config['label'], index_config['property']) in constraint_properties:
                        logger.debug(f"Skipping index for {index_config['label']}.{index_config['property']} - constraint already exists")
                        continue

                    index_def = IndexDefinition(
                        label=index_config['label'],
                        property=index_config['property'],
                        index_type=index_config.get('type', 'btree'),
                        name=index_config.get('name')
                    )

                    result = self.create_index(index_def)
                    if result['success']:
                        stats.indexes_created += 1
                    else:
                        stats.failed_operations += 1
                        stats.errors.append(f"Index creation failed: {result['error']}")

                except Exception as e:
                    stats.failed_operations += 1
                    error_msg = f"Failed to create index for {index_config}: {str(e)}"
                    stats.errors.append(error_msg)
                    logger.error(error_msg)

        logger.success(f"Index creation completed: {stats.indexes_created} indexes, {stats.constraints_created} constraints created")

        if stats.failed_operations > 0:
            logger.warning(f"{stats.failed_operations} operations failed")

        return stats

    def create_index(self, index_def: IndexDefinition) -> Dict[str, Any]:
        """
        Create a single index

        Args:
            index_def: Index definition

        Returns:
            Creation result
        """
        try:
            # Generate index name if not provided
            index_name = index_def.name or f"idx_{index_def.label.lower()}_{index_def.property.lower()}"

            # Check if index already exists
            existing_indexes = self.list_indexes()
            for existing in existing_indexes:
                if (existing['label'] == index_def.label and
                    existing['property'] == index_def.property):
                    logger.info(f"Index already exists: {index_name}")
                    return {'success': True, 'message': 'Index already exists', 'existed': True}

            # Create the index based on type
            if index_def.index_type.lower() == 'fulltext':
                query = f"CREATE FULLTEXT INDEX {index_name} FOR (n:{index_def.label}) ON EACH [n.{index_def.property}]"
            else:
                # Default btree index
                query = f"CREATE INDEX {index_name} FOR (n:{index_def.label}) ON (n.{index_def.property})"

            self.connection_manager.execute_write_query(query)

            logger.success(f"✔ Created index: {index_name} on {index_def.label}.{index_def.property}")
            return {'success': True, 'message': f'Index {index_name} created successfully'}

        except Exception as e:
            error_msg = f"Failed to create index {index_name}: {str(e)}"
            logger.error(error_msg)
            return {'success': False, 'error': error_msg}

    def create_constraint(self, constraint_def: ConstraintDefinition) -> Dict[str, Any]:
        """
        Create a single constraint

        Args:
            constraint_def: Constraint definition

        Returns:
            Creation result
        """
        try:
            # Generate constraint name if not provided
            constraint_name = constraint_def.name or f"constraint_{constraint_def.label.lower()}_{constraint_def.property.lower()}"

            # Check if constraint already exists
            existing_constraints = self.list_constraints()
            for existing in existing_constraints:
                # Match by label and property (type can vary in format between config and Neo4j)
                if (existing['label'] == constraint_def.label and
                    existing['property'] == constraint_def.property):
                    # Constraint exists - check if it's the same type
                    existing_type = existing['type'].upper()
                    requested_type = constraint_def.constraint_type.upper()

                    # Map common type aliases
                    if requested_type == 'UNIQUE' and 'UNIQUENESS' in existing_type:
                        logger.info(f"Constraint already exists: {constraint_name}")
                        return {'success': True, 'message': 'Constraint already exists', 'existed': True}
                    elif existing_type == requested_type:
                        logger.info(f"Constraint already exists: {constraint_name}")
                        return {'success': True, 'message': 'Constraint already exists', 'existed': True}

            # Check for conflicting indexes and drop them (only regular indexes, not constraint-owned ones)
            existing_indexes = self.list_indexes()
            for existing in existing_indexes:
                if (existing['label'] == constraint_def.label and
                    existing['property'] == constraint_def.property):
                    # Check if this index belongs to a constraint - if so, skip it
                    is_constraint_index = any(
                        c['label'] == constraint_def.label and
                        c['property'] == constraint_def.property
                        for c in existing_constraints
                    )

                    if is_constraint_index:
                        logger.debug(f"Skipping index {existing.get('name')} - belongs to existing constraint")
                        continue

                    # Drop the conflicting regular index
                    drop_index_name = existing.get('name', f"idx_{constraint_def.label.lower()}_{constraint_def.property.lower()}")
                    logger.info(f"Dropping conflicting index {drop_index_name} before creating constraint")
                    try:
                        drop_query = f"DROP INDEX {drop_index_name}"
                        self.connection_manager.execute_write_query(drop_query)
                        logger.info(f"✔ Dropped index: {drop_index_name}")
                    except Exception as drop_error:
                        logger.warning(f"Failed to drop index {drop_index_name}: {drop_error}")

            # Create the constraint based on type
            if constraint_def.constraint_type.lower() == 'unique':
                query = f"CREATE CONSTRAINT {constraint_name} FOR (n:{constraint_def.label}) REQUIRE n.{constraint_def.property} IS UNIQUE"
            elif constraint_def.constraint_type.lower() == 'existence':
                query = f"CREATE CONSTRAINT {constraint_name} FOR (n:{constraint_def.label}) REQUIRE n.{constraint_def.property} IS NOT NULL"
            elif constraint_def.constraint_type.lower() == 'node_key':
                query = f"CREATE CONSTRAINT {constraint_name} FOR (n:{constraint_def.label}) REQUIRE (n.{constraint_def.property}) IS NODE KEY"
            else:
                raise ValueError(f"Unsupported constraint type: {constraint_def.constraint_type}")

            self.connection_manager.execute_write_query(query)

            logger.success(f"✔ Created constraint: {constraint_name} on {constraint_def.label}.{constraint_def.property}")
            return {'success': True, 'message': f'Constraint {constraint_name} created successfully'}

        except Exception as e:
            error_msg = f"Failed to create constraint {constraint_name}: {str(e)}"
            logger.error(error_msg)
            return {'success': False, 'error': error_msg}

    def list_indexes(self) -> List[Dict[str, Any]]:
        """List all existing indexes"""
        try:
            query = "SHOW INDEXES"
            results = self.connection_manager.execute_query(query)

            indexes = []
            for result in results:
                # Parse index information
                index_info = {
                    'name': result.get('name', ''),
                    'label': result.get('labelsOrTypes', [''])[0] if result.get('labelsOrTypes') else '',
                    'property': result.get('properties', [''])[0] if result.get('properties') else '',
                    'type': result.get('type', ''),
                    'state': result.get('state', ''),
                    'uniqueness': result.get('uniqueness', '')
                }
                indexes.append(index_info)

            return indexes

        except Exception as e:
            logger.error(f"Failed to list indexes: {e}")
            return []

    def list_constraints(self) -> List[Dict[str, Any]]:
        """List all existing constraints"""
        try:
            query = "SHOW CONSTRAINTS"
            results = self.connection_manager.execute_query(query)

            constraints = []
            for result in results:
                # Parse constraint information
                constraint_info = {
                    'name': result.get('name', ''),
                    'label': result.get('labelsOrTypes', [''])[0] if result.get('labelsOrTypes') else '',
                    'property': result.get('properties', [''])[0] if result.get('properties') else '',
                    'type': result.get('type', ''),
                    'details': result.get('details', '')
                }
                constraints.append(constraint_info)

            return constraints

        except Exception as e:
            logger.error(f"Failed to list constraints: {e}")
            return []

    def drop_index(self, index_name: str) -> Dict[str, Any]:
        """Drop an index by name"""
        try:
            query = f"DROP INDEX {index_name}"
            self.connection_manager.execute_write_query(query)

            logger.success(f"✔ Dropped index: {index_name}")
            return {'success': True, 'message': f'Index {index_name} dropped successfully'}

        except Exception as e:
            error_msg = f"Failed to drop index {index_name}: {str(e)}"
            logger.error(error_msg)
            return {'success': False, 'error': error_msg}

    def drop_constraint(self, constraint_name: str) -> Dict[str, Any]:
        """Drop a constraint by name"""
        try:
            query = f"DROP CONSTRAINT {constraint_name}"
            self.connection_manager.execute_write_query(query)

            logger.success(f"✔ Dropped constraint: {constraint_name}")
            return {'success': True, 'message': f'Constraint {constraint_name} dropped successfully'}

        except Exception as e:
            error_msg = f"Failed to drop constraint {constraint_name}: {str(e)}"
            logger.error(error_msg)
            return {'success': False, 'error': error_msg}

    def analyze_index_usage(self) -> Dict[str, Any]:
        """Analyze index usage statistics"""
        try:
            # Query for index usage statistics (Neo4j 4.4+)
            usage_query = """
            CALL db.stats.retrieve('QUERIES') YIELD section, data
            WHERE section = 'INDEX_USAGE'
            RETURN data
            """

            # Fallback: basic index information
            fallback_query = """
            SHOW INDEXES YIELD name, labelsOrTypes, properties, type, state, uniqueness
            RETURN name, labelsOrTypes, properties, type, state, uniqueness
            """

            try:
                results = self.connection_manager.execute_query(usage_query)
                return {'usage_stats': results}
            except Exception:
                # Use fallback
                results = self.connection_manager.execute_query(fallback_query)
                return {'index_info': results}

        except Exception as e:
            logger.error(f"Failed to analyze index usage: {e}")
            return {'error': str(e)}

    def optimize_indexes(self) -> Dict[str, Any]:
        """Optimize indexes for better performance"""
        try:
            optimization_results = []

            # Get current indexes
            indexes = self.list_indexes()

            # Analyze each index
            for index in indexes:
                if index['state'].lower() != 'online':
                    optimization_results.append({
                        'index': index['name'],
                        'issue': f"Index is in {index['state']} state",
                        'recommendation': 'Consider rebuilding the index'
                    })

            # Check for missing recommended indexes
            recommended_indexes = self._get_recommended_indexes()
            existing_index_keys = {(idx['label'], idx['property']) for idx in indexes}

            for rec_label, rec_property in recommended_indexes:
                if (rec_label, rec_property) not in existing_index_keys:
                    optimization_results.append({
                        'missing_index': f"{rec_label}.{rec_property}",
                        'recommendation': f'Consider creating index on {rec_label}.{rec_property} for better performance'
                    })

            return {
                'optimization_results': optimization_results,
                'total_indexes': len(indexes),
                'total_recommendations': len(optimization_results)
            }

        except Exception as e:
            logger.error(f"Failed to optimize indexes: {e}")
            return {'error': str(e)}

    def _get_recommended_indexes(self) -> List[Tuple[str, str]]:
        """Get list of recommended indexes based on common query patterns"""
        return [
            # Core entity indexes
            ('Account', 'accountid'),
            ('Account', 'name'),
            ('Contact', 'contactid'),
            ('Contact', 'emailaddress1'),
            ('Lead', 'leadid'),
            ('Opportunity', 'opportunityid'),
            ('Order', 'salesorderid'),
            ('Invoice', 'invoiceid'),

            # Activity indexes
            ('Email', 'regardingobjectid'),
            ('PhoneCall', 'regardingobjectid'),
            ('Appointment', 'regardingobjectid'),
            ('Note', 'objectid'),

            # Common date fields for time-based queries
            ('Account', 'createdon'),
            ('Contact', 'createdon'),
            ('Lead', 'createdon'),
            ('Opportunity', 'createdon'),

            # Status fields for filtering
            ('Lead', 'leadstatus'),
            ('Opportunity', 'statecode'),
            ('Order', 'statecode'),
            ('Invoice', 'statecode')
        ]

    def create_performance_indexes(self) -> IndexStats:
        """Create additional performance-oriented indexes"""
        stats = IndexStats()

        logger.info("Creating performance-oriented indexes")

        # Additional performance indexes beyond basic configuration
        performance_indexes = [
            # Composite indexes for common query patterns
            IndexDefinition('Account', 'name', 'btree', 'idx_account_name_performance'),
            IndexDefinition('Contact', 'fullname', 'btree', 'idx_contact_fullname_performance'),
            IndexDefinition('Lead', 'companyname', 'btree', 'idx_lead_company_performance'),
            IndexDefinition('Opportunity', 'estimatedvalue', 'btree', 'idx_opportunity_value_performance'),

            # Full-text search indexes
            IndexDefinition('Account', 'name', 'fulltext', 'fulltext_account_name'),
            IndexDefinition('Contact', 'fullname', 'fulltext', 'fulltext_contact_name'),
            IndexDefinition('Lead', 'companyname', 'fulltext', 'fulltext_lead_company'),
            IndexDefinition('Note', 'notetext', 'fulltext', 'fulltext_note_content'),
        ]

        for index_def in performance_indexes:
            try:
                result = self.create_index(index_def)
                if result['success']:
                    if not result.get('existed', False):
                        stats.indexes_created += 1
                else:
                    stats.failed_operations += 1
                    stats.errors.append(result['error'])

            except Exception as e:
                stats.failed_operations += 1
                error_msg = f"Failed to create performance index {index_def.name}: {str(e)}"
                stats.errors.append(error_msg)
                logger.error(error_msg)

        logger.success(f"Performance index creation completed: {stats.indexes_created} indexes created")
        return stats

    def get_index_status_report(self) -> Dict[str, Any]:
        """Generate a comprehensive index status report"""
        try:
            indexes = self.list_indexes()
            constraints = self.list_constraints()

            # Categorize indexes
            online_indexes = [idx for idx in indexes if idx['state'].lower() == 'online']
            failed_indexes = [idx for idx in indexes if idx['state'].lower() == 'failed']
            unique_indexes = [idx for idx in indexes if idx['uniqueness'].lower() == 'unique']

            # Performance metrics
            index_coverage = len(online_indexes) / max(len(self._get_recommended_indexes()), 1) * 100

            report = {
                'summary': {
                    'total_indexes': len(indexes),
                    'online_indexes': len(online_indexes),
                    'failed_indexes': len(failed_indexes),
                    'unique_indexes': len(unique_indexes),
                    'total_constraints': len(constraints),
                    'index_coverage_percentage': round(index_coverage, 2)
                },
                'indexes': indexes,
                'constraints': constraints,
                'failed_indexes': failed_indexes,
                'recommendations': self.optimize_indexes(),
                'generated_at': datetime.now().isoformat()
            }

            return report

        except Exception as e:
            logger.error(f"Failed to generate index status report: {e}")
            return {'error': str(e)}