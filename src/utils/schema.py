"""
Neo4j Schema Management Module

This module handles the creation and management of Neo4j database schema,
including constraints, indexes, and validation.
"""

import os
import yaml
from typing import Dict, Any, List, Tuple
from pathlib import Path
from loguru import logger
from neo4j import GraphDatabase
from neo4j.exceptions import ClientError, ServiceUnavailable
from dotenv import load_dotenv


def load_config() -> Dict[str, Any]:
    """Load configuration from config.yaml with environment variable substitution"""
    # Load environment variables from .env file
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


class Neo4jSchemaManager:
    """Neo4j Schema Management Class"""
    
    def __init__(self):
        """Initialize schema manager with Neo4j connection"""
        self.config = load_config()
        self.neo4j_config = self.config['neo4j']
        self.driver = None
        
    def connect(self) -> bool:
        """Establish connection to Neo4j database"""
        try:
            uri = self.neo4j_config['uri']
            username = self.neo4j_config['username']
            password = self.neo4j_config['password']
            
            logger.info(f"Connecting to Neo4j at: {uri}")
            
            self.driver = GraphDatabase.driver(uri, auth=(username, password))
            
            # Test connection
            with self.driver.session() as session:
                result = session.run("RETURN 'Connected' as status")
                record = result.single()
                if record:
                    logger.success("✔ Connected to Neo4j successfully")
                    return True
                    
        except Exception as e:
            logger.error(f"✘ Failed to connect to Neo4j: {str(e)}")
            return False
        
        return False
    
    def close(self):
        """Close Neo4j connection"""
        if self.driver:
            self.driver.close()
            logger.info("Neo4j connection closed")
    
    def create_constraints(self) -> List[Tuple[bool, str]]:
        """Create uniqueness constraints from configuration"""
        results = []
        constraints = self.neo4j_config.get('constraints', [])
        
        logger.info(f"Creating {len(constraints)} constraints...")
        
        database = self.neo4j_config.get('database', 'neo4j')
        
        with self.driver.session(database=database) as session:
            for constraint in constraints:
                label = constraint['label']
                property_name = constraint['property']
                constraint_type = constraint['type']
                
                constraint_name = f"{label.lower()}_{property_name}_unique"
                
                if constraint_type == 'unique':
                    cypher = f"""
                    CREATE CONSTRAINT {constraint_name} IF NOT EXISTS
                    FOR (n:{label})
                    REQUIRE n.{property_name} IS UNIQUE
                    """
                    
                    try:
                        session.run(cypher)
                        success_msg = f"✔ Created constraint: {constraint_name}"
                        logger.success(success_msg)
                        results.append((True, success_msg))
                        
                    except ClientError as e:
                        if "EquivalentSchemaRuleAlreadyExistsException" in str(e):
                            info_msg = f"ℹ Constraint already exists: {constraint_name}"
                            logger.info(info_msg)
                            results.append((True, info_msg))
                        else:
                            error_msg = f"✘ Failed to create constraint {constraint_name}: {str(e)}"
                            logger.error(error_msg)
                            results.append((False, error_msg))
                    except Exception as e:
                        error_msg = f"✘ Failed to create constraint {constraint_name}: {str(e)}"
                        logger.error(error_msg)
                        results.append((False, error_msg))
        
        return results
    
    def create_indexes(self) -> List[Tuple[bool, str]]:
        """Create indexes from configuration, skipping those already covered by constraints"""
        results = []
        indexes = self.neo4j_config.get('indexes', [])
        constraints = self.neo4j_config.get('constraints', [])
        
        # Get properties already covered by unique constraints
        constraint_properties = set()
        for constraint in constraints:
            if constraint['type'] == 'unique':
                constraint_key = f"{constraint['label'].lower()}_{constraint['property']}"
                constraint_properties.add(constraint_key)
        
        logger.info(f"Creating indexes (skipping {len(constraint_properties)} constraint-backed indexes)...")
        
        database = self.neo4j_config.get('database', 'neo4j')
        
        with self.driver.session(database=database) as session:
            for index in indexes:
                label = index['label']
                property_name = index['property']
                
                index_key = f"{label.lower()}_{property_name}"
                index_name = f"{index_key}_idx"
                
                # Skip if this property already has a unique constraint (which creates an index)
                if index_key in constraint_properties:
                    info_msg = f"ℹ Index {index_name} skipped - covered by unique constraint"
                    logger.info(info_msg)
                    results.append((True, info_msg))
                    continue
                
                cypher = f"""
                CREATE INDEX {index_name} IF NOT EXISTS
                FOR (n:{label})
                ON (n.{property_name})
                """
                
                try:
                    session.run(cypher)
                    success_msg = f"✔ Created index: {index_name}"
                    logger.success(success_msg)
                    results.append((True, success_msg))
                    
                except ClientError as e:
                    if "EquivalentSchemaRuleAlreadyExistsException" in str(e):
                        info_msg = f"ℹ Index already exists: {index_name}"
                        logger.info(info_msg)
                        results.append((True, info_msg))
                    else:
                        error_msg = f"✘ Failed to create index {index_name}: {str(e)}"
                        logger.error(error_msg)
                        results.append((False, error_msg))
                except Exception as e:
                    error_msg = f"✘ Failed to create index {index_name}: {str(e)}"
                    logger.error(error_msg)
                    results.append((False, error_msg))
        
        return results
    
    def validate_schema(self) -> Dict[str, Any]:
        """Validate created schema objects"""
        validation_results = {
            'constraints': [],
            'indexes': [],
            'summary': {'constraints_valid': 0, 'indexes_valid': 0, 'total_issues': 0}
        }
        
        database = self.neo4j_config.get('database', 'neo4j')
        
        try:
            with self.driver.session(database=database) as session:
                # Check constraints
                logger.info("Validating constraints...")
                constraint_query = "SHOW CONSTRAINTS"
                constraint_result = session.run(constraint_query)
                
                existing_constraints = []
                for record in constraint_result:
                    existing_constraints.append({
                        'name': record.get('name', ''),
                        'type': record.get('type', ''),
                        'entityType': record.get('entityType', ''),
                        'labelsOrTypes': record.get('labelsOrTypes', []),
                        'properties': record.get('properties', [])
                    })
                
                # Validate expected constraints
                expected_constraints = self.neo4j_config.get('constraints', [])
                for expected in expected_constraints:
                    expected_name = f"{expected['label'].lower()}_{expected['property']}_unique"
                    found = any(c['name'] == expected_name for c in existing_constraints)
                    
                    if found:
                        validation_results['constraints'].append({
                            'name': expected_name,
                            'status': 'valid',
                            'message': f"✔ Constraint {expected_name} exists"
                        })
                        validation_results['summary']['constraints_valid'] += 1
                    else:
                        validation_results['constraints'].append({
                            'name': expected_name,
                            'status': 'missing',
                            'message': f"✘ Constraint {expected_name} missing"
                        })
                        validation_results['summary']['total_issues'] += 1
                
                # Check indexes
                logger.info("Validating indexes...")
                index_query = "SHOW INDEXES"
                index_result = session.run(index_query)
                
                existing_indexes = []
                for record in index_result:
                    existing_indexes.append({
                        'name': record.get('name', ''),
                        'type': record.get('type', ''),
                        'entityType': record.get('entityType', ''),
                        'labelsOrTypes': record.get('labelsOrTypes', []),
                        'properties': record.get('properties', [])
                    })
                
                # Validate expected indexes
                expected_indexes = self.neo4j_config.get('indexes', [])
                constraints = self.neo4j_config.get('constraints', [])
                
                # Get properties already covered by unique constraints
                constraint_properties = set()
                for constraint in constraints:
                    if constraint['type'] == 'unique':
                        constraint_key = f"{constraint['label'].lower()}_{constraint['property']}"
                        constraint_properties.add(constraint_key)
                
                for expected in expected_indexes:
                    expected_name = f"{expected['label'].lower()}_{expected['property']}_idx"
                    index_key = f"{expected['label'].lower()}_{expected['property']}"
                    
                    # If this property is covered by a unique constraint, check for constraint-backed index
                    if index_key in constraint_properties:
                        # For constraint-backed indexes, check if any index exists for this label+property
                        constraint_backed_index_exists = any(
                            expected['label'] in i.get('labelsOrTypes', []) and 
                            expected['property'] in i.get('properties', [])
                            for i in existing_indexes
                        )
                        
                        if constraint_backed_index_exists:
                            validation_results['indexes'].append({
                                'name': expected_name,
                                'status': 'valid',
                                'message': f"✔ Index {expected_name} exists (constraint-backed)"
                            })
                            validation_results['summary']['indexes_valid'] += 1
                        else:
                            validation_results['indexes'].append({
                                'name': expected_name,
                                'status': 'missing',
                                'message': f"✘ Index {expected_name} missing (constraint should create this)"
                            })
                            validation_results['summary']['total_issues'] += 1
                    else:
                        # For regular indexes, check by name
                        found = any(i['name'] == expected_name for i in existing_indexes)
                        
                        if found:
                            validation_results['indexes'].append({
                                'name': expected_name,
                                'status': 'valid',
                                'message': f"✔ Index {expected_name} exists"
                            })
                            validation_results['summary']['indexes_valid'] += 1
                        else:
                            validation_results['indexes'].append({
                                'name': expected_name,
                                'status': 'missing',
                                'message': f"✘ Index {expected_name} missing"
                            })
                            validation_results['summary']['total_issues'] += 1
                        
        except Exception as e:
            logger.error(f"✘ Schema validation failed: {str(e)}")
            validation_results['error'] = str(e)
        
        return validation_results
    
    def initialize_schema(self) -> Tuple[bool, Dict[str, Any]]:
        """Initialize complete Neo4j schema"""
        logger.info("🔧 Initializing Neo4j schema...")
        
        results = {
            'connection': False,
            'constraints': [],
            'indexes': [],
            'validation': {},
            'summary': {
                'total_constraints': 0,
                'successful_constraints': 0,
                'total_indexes': 0,
                'successful_indexes': 0,
                'errors': 0
            }
        }
        
        try:
            # Step 1: Connect to Neo4j
            if not self.connect():
                return False, results
            
            results['connection'] = True
            
            # Step 2: Create constraints
            logger.info("\n" + "="*50)
            logger.info("Creating Constraints")
            logger.info("="*50)
            
            constraint_results = self.create_constraints()
            results['constraints'] = constraint_results
            results['summary']['total_constraints'] = len(constraint_results)
            results['summary']['successful_constraints'] = sum(1 for success, _ in constraint_results if success)
            
            # Step 3: Create indexes
            logger.info("\n" + "="*50)
            logger.info("Creating Indexes")
            logger.info("="*50)
            
            index_results = self.create_indexes()
            results['indexes'] = index_results
            results['summary']['total_indexes'] = len(index_results)
            results['summary']['successful_indexes'] = sum(1 for success, _ in index_results if success)
            
            # Step 4: Validate schema
            logger.info("\n" + "="*50)
            logger.info("Validating Schema")
            logger.info("="*50)
            
            validation_results = self.validate_schema()
            results['validation'] = validation_results
            
            # Calculate total errors
            constraint_errors = sum(1 for success, _ in constraint_results if not success)
            index_errors = sum(1 for success, _ in index_results if not success)
            results['summary']['errors'] = constraint_errors + index_errors + validation_results['summary']['total_issues']
            
            # Summary
            logger.info("\n" + "="*50)
            logger.info("Schema Initialization Summary")
            logger.info("="*50)
            
            logger.info(f"Constraints: {results['summary']['successful_constraints']}/{results['summary']['total_constraints']} successful")
            logger.info(f"Indexes: {results['summary']['successful_indexes']}/{results['summary']['total_indexes']} successful")
            logger.info(f"Validation Issues: {validation_results['summary']['total_issues']}")
            
            if results['summary']['errors'] == 0:
                logger.success("✔ Schema initialization completed successfully!")
                return True, results
            else:
                logger.warning(f"⚠ Schema initialization completed with {results['summary']['errors']} issues")
                return False, results
                
        except Exception as e:
            logger.error(f"✘ Schema initialization failed: {str(e)}")
            results['error'] = str(e)
            return False, results
            
        finally:
            self.close()


def initialize_neo4j_schema() -> Tuple[bool, Dict[str, Any]]:
    """Main function to initialize Neo4j schema"""
    schema_manager = Neo4jSchemaManager()
    return schema_manager.initialize_schema()


def validate_neo4j_schema() -> Dict[str, Any]:
    """Main function to validate Neo4j schema"""
    schema_manager = Neo4jSchemaManager()
    
    try:
        if not schema_manager.connect():
            return {'error': 'Failed to connect to Neo4j'}
        
        validation_results = schema_manager.validate_schema()
        return validation_results
        
    finally:
        schema_manager.close()