"""
Graph Transformer - Main Transformation Orchestrator

This module orchestrates the complete transformation of D365 data to Neo4j graph format,
integrating schema mapping, field transformation, relationship building, validation,
and business rules.
"""

from typing import Dict, List, Any, Optional, Tuple
from dataclasses import dataclass
from datetime import datetime
import json
from pathlib import Path
from loguru import logger

from .schema_mapper import GraphSchemaMapper, NodeSchema, RelationshipSchema
from .field_mapper import FieldMapper, EntityFieldMapping
from .relationship_builder import RelationshipBuilder, RelationshipRecord
from .data_validator import DataValidator, DataQualityMetrics
from .business_rules import BusinessRulesEngine, RuleSetExecutionResult


@dataclass
class TransformationResult:
    """Result of entity transformation"""
    entity_name: str
    total_records: int
    successful_transformations: int
    failed_transformations: int
    nodes: List[Dict[str, Any]]
    relationships: List[RelationshipRecord]
    data_quality_metrics: DataQualityMetrics
    transformation_metadata: Dict[str, Any]


@dataclass
class GraphTransformationResult:
    """Result of complete graph transformation"""
    total_entities: int
    total_records: int
    total_nodes: int
    total_relationships: int
    entity_results: Dict[str, TransformationResult]
    overall_quality_score: float
    transformation_summary: Dict[str, Any]
    cypher_statements: List[str]


class GraphTransformer:
    """
    Main transformer that orchestrates the complete D365 to Neo4j transformation
    """
    
    def __init__(self, config_path: Optional[str] = None):
        """Initialize graph transformer"""
        self.config_path = config_path or "config.yaml"
        self.config = self._load_config()
        
        # Initialize transformation components
        self.schema_mapper = GraphSchemaMapper(self.config_path)
        self.field_mapper = FieldMapper(self.config)
        self.relationship_builder = RelationshipBuilder(self.config, self.schema_mapper)
        self.data_validator = DataValidator(self.config, self.field_mapper)
        self.business_rules_engine = BusinessRulesEngine(self.config)
        
        logger.info("GraphTransformer initialized with all transformation components")
    
    def _load_config(self) -> Dict[str, Any]:
        """Load configuration from YAML file"""
        import yaml
        config_file = Path(self.config_path)
        if not config_file.exists():
            raise FileNotFoundError(f"Configuration file not found: {self.config_path}")
        
        with open(config_file, 'r') as f:
            return yaml.safe_load(f)
    
    def transform_entity_data(
        self, 
        entity_name: str, 
        raw_records: List[Dict[str, Any]],
        all_entity_data: Optional[Dict[str, List[Dict[str, Any]]]] = None
    ) -> TransformationResult:
        """Transform raw D365 entity data to Neo4j graph format"""
        
        logger.info(f"Starting transformation for {entity_name} ({len(raw_records)} records)")
        start_time = datetime.utcnow()
        
        # Initialize transformation tracking
        nodes = []
        relationships = []
        successful_transformations = 0
        failed_transformations = 0
        transformation_errors = []
        
        # Get entity schema
        node_schema = self.schema_mapper.get_node_schema(entity_name)
        if not node_schema:
            raise ValueError(f"No schema found for entity: {entity_name}")
        
        # Transform each record
        for record_index, raw_record in enumerate(raw_records):
            try:
                # Step 1: Field mapping
                mapped_record = self.field_mapper.map_entity_fields(entity_name, raw_record)
                
                # Step 2: Apply business rules
                rule_result = self.business_rules_engine.execute_rules_for_record(entity_name, mapped_record)
                transformed_record = rule_result.final_record
                
                # Step 3: Add entity metadata
                transformed_record = self._add_entity_metadata(entity_name, transformed_record, record_index)
                
                # Step 4: Validate transformed record
                validation_result = self.data_validator.validate_entity_record(entity_name, transformed_record)
                
                if validation_result.is_valid:
                    # Step 5: Create node record
                    node = self._create_node_record(entity_name, transformed_record, node_schema)
                    nodes.append(node)
                    successful_transformations += 1
                else:
                    failed_transformations += 1
                    error_msg = f"Validation failed for record {record_index}: {[r.message for r in validation_result.results if r.severity == 'error']}"
                    transformation_errors.append(error_msg)
                    logger.warning(error_msg)
                
            except Exception as e:
                failed_transformations += 1
                error_msg = f"Transformation failed for record {record_index}: {str(e)}"
                transformation_errors.append(error_msg)
                logger.error(error_msg)
        
        # Step 6: Build relationships
        if successful_transformations > 0:
            try:
                entity_relationships = self.relationship_builder.build_relationships_for_entity(
                    entity_name, nodes, all_entity_data
                )
                relationships = self.relationship_builder.deduplicate_relationships(entity_relationships)
                logger.info(f"Built {len(relationships)} relationships for {entity_name}")
            except Exception as e:
                logger.error(f"Relationship building failed for {entity_name}: {str(e)}")
        
        # Step 7: Calculate data quality metrics
        data_quality_metrics = self.data_validator.validate_dataset(entity_name, nodes)
        
        # Step 8: Create transformation metadata
        end_time = datetime.utcnow()
        transformation_metadata = {
            "start_time": start_time.isoformat(),
            "end_time": end_time.isoformat(),
            "duration_seconds": (end_time - start_time).total_seconds(),
            "transformation_errors": transformation_errors,
            "business_rules_applied": len(self.business_rules_engine.rules.get(entity_name, [])),
            "schema_version": "1.0",
            "transformer_version": "1.0"
        }
        
        result = TransformationResult(
            entity_name=entity_name,
            total_records=len(raw_records),
            successful_transformations=successful_transformations,
            failed_transformations=failed_transformations,
            nodes=nodes,
            relationships=relationships,
            data_quality_metrics=data_quality_metrics,
            transformation_metadata=transformation_metadata
        )
        
        logger.info(f"Transformation complete for {entity_name}: {successful_transformations}/{len(raw_records)} successful")
        return result
    
    def transform_all_entities(
        self, 
        entity_data: Dict[str, List[Dict[str, Any]]]
    ) -> GraphTransformationResult:
        """Transform all entity data to complete graph format"""
        
        logger.info(f"Starting complete graph transformation for {len(entity_data)} entities")
        start_time = datetime.utcnow()
        
        entity_results = {}
        total_records = 0
        total_nodes = 0
        total_relationships = 0
        total_quality_scores = []
        
        # Transform each entity
        for entity_name, records in entity_data.items():
            if not records:
                logger.warning(f"No records found for entity: {entity_name}")
                continue
            
            total_records += len(records)
            
            try:
                # Transform entity with access to all entity data for relationship building
                result = self.transform_entity_data(entity_name, records, entity_data)
                entity_results[entity_name] = result
                
                total_nodes += result.successful_transformations
                total_relationships += len(result.relationships)
                total_quality_scores.append(result.data_quality_metrics.overall_quality_score)
                
            except Exception as e:
                logger.error(f"Failed to transform entity {entity_name}: {str(e)}")
                # Create empty result for failed entity
                entity_results[entity_name] = TransformationResult(
                    entity_name=entity_name,
                    total_records=len(records),
                    successful_transformations=0,
                    failed_transformations=len(records),
                    nodes=[],
                    relationships=[],
                    data_quality_metrics=self._create_empty_quality_metrics(),
                    transformation_metadata={"error": str(e)}
                )
        
        # Calculate overall metrics
        overall_quality_score = sum(total_quality_scores) / len(total_quality_scores) if total_quality_scores else 0.0
        
        # Generate Cypher schema statements
        cypher_statements = self.schema_mapper.generate_cypher_schema()
        
        # Create transformation summary
        end_time = datetime.utcnow()
        transformation_summary = {
            "start_time": start_time.isoformat(),
            "end_time": end_time.isoformat(),
            "duration_seconds": (end_time - start_time).total_seconds(),
            "entities_processed": len(entity_data),
            "entities_successful": len([r for r in entity_results.values() if r.successful_transformations > 0]),
            "entities_failed": len([r for r in entity_results.values() if r.successful_transformations == 0]),
            "transformation_config": {
                "schema_validation": True,
                "business_rules_enabled": True,
                "relationship_building": True,
                "data_quality_checks": True
            }
        }
        
        result = GraphTransformationResult(
            total_entities=len(entity_data),
            total_records=total_records,
            total_nodes=total_nodes,
            total_relationships=total_relationships,
            entity_results=entity_results,
            overall_quality_score=overall_quality_score,
            transformation_summary=transformation_summary,
            cypher_statements=cypher_statements
        )
        
        logger.info(f"Complete graph transformation finished: {total_nodes} nodes, {total_relationships} relationships")
        return result
    
    def _add_entity_metadata(
        self, 
        entity_name: str, 
        record: Dict[str, Any], 
        record_index: int
    ) -> Dict[str, Any]:
        """Add entity metadata to transformed record"""
        
        # Set entity type for business rules
        record['entity_type'] = entity_name
        
        # Add transformation metadata
        record['transformation_metadata'] = {
            'source_system': 'D365',
            'transformation_timestamp': datetime.utcnow().isoformat() + 'Z',
            'record_index': record_index,
            'schema_version': '1.0'
        }
        
        return record
    
    def _create_node_record(
        self, 
        entity_name: str, 
        transformed_record: Dict[str, Any], 
        node_schema: NodeSchema
    ) -> Dict[str, Any]:
        """Create a node record for Neo4j"""
        
        node = {
            'label': node_schema.label,
            'properties': {}
        }
        
        # Map properties according to schema
        for property_name, data_type in node_schema.properties.items():
            if property_name in transformed_record:
                value = transformed_record[property_name]
                # Convert value to appropriate type for Neo4j
                node['properties'][property_name] = self._convert_value_for_neo4j(value, data_type)
        
        # Ensure primary key is present
        primary_key_value = transformed_record.get(node_schema.primary_key)
        if primary_key_value:
            node['properties'][node_schema.primary_key] = str(primary_key_value)
        
        return node
    
    def _convert_value_for_neo4j(self, value: Any, data_type: str) -> Any:
        """Convert value to appropriate type for Neo4j"""
        if value is None:
            return None
        
        if data_type == 'STRING':
            return str(value)
        elif data_type == 'INTEGER':
            try:
                return int(float(value))
            except (ValueError, TypeError):
                return None
        elif data_type == 'FLOAT':
            try:
                return float(value)
            except (ValueError, TypeError):
                return None
        elif data_type == 'BOOLEAN':
            if isinstance(value, bool):
                return value
            elif isinstance(value, (int, float)):
                return value != 0
            elif isinstance(value, str):
                return value.lower() in ('true', '1', 'yes', 'on')
            else:
                return bool(value)
        elif data_type == 'DATETIME':
            if isinstance(value, str):
                return value
            elif isinstance(value, datetime):
                return value.isoformat()
            else:
                return str(value)
        else:
            return str(value)
    
    def _create_empty_quality_metrics(self) -> DataQualityMetrics:
        """Create empty data quality metrics for failed transformations"""
        from .data_validator import DataQualityMetrics
        return DataQualityMetrics(
            total_records=0,
            valid_records=0,
            invalid_records=0,
            completeness_score=0.0,
            accuracy_score=0.0,
            consistency_score=0.0,
            overall_quality_score=0.0,
            validation_results=[]
        )
    
    def export_transformation_result(
        self, 
        result: GraphTransformationResult, 
        output_dir: str = "output/transform"
    ) -> Dict[str, str]:
        """Export transformation results to files"""
        
        output_path = Path(output_dir)
        output_path.mkdir(parents=True, exist_ok=True)
        
        exported_files = {}
        timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
        
        # Export nodes by entity
        for entity_name, entity_result in result.entity_results.items():
            if entity_result.nodes:
                nodes_file = output_path / f"nodes_{entity_name}_{timestamp}.json"
                with open(nodes_file, 'w', encoding='utf-8') as f:
                    json.dump(entity_result.nodes, f, indent=2, default=str)
                exported_files[f"nodes_{entity_name}"] = str(nodes_file)
        
        # Export all relationships
        all_relationships = []
        for entity_result in result.entity_results.values():
            for rel in entity_result.relationships:
                all_relationships.append({
                    'type': rel.relationship_type,
                    'from_node_id': rel.from_node_id,
                    'from_node_label': rel.from_node_label,
                    'to_node_id': rel.to_node_id,
                    'to_node_label': rel.to_node_label,
                    'properties': rel.properties,
                    'created_at': rel.created_at,
                    'source_entity': rel.source_entity
                })
        
        if all_relationships:
            relationships_file = output_path / f"relationships_{timestamp}.json"
            with open(relationships_file, 'w', encoding='utf-8') as f:
                json.dump(all_relationships, f, indent=2, default=str)
            exported_files["relationships"] = str(relationships_file)
        
        # Export Cypher schema
        if result.cypher_statements:
            schema_file = output_path / f"schema_{timestamp}.cypher"
            with open(schema_file, 'w', encoding='utf-8') as f:
                f.write("// Neo4j Schema Creation Statements\\n")
                f.write(f"// Generated on {datetime.utcnow().isoformat()}\\n\\n")
                for statement in result.cypher_statements:
                    f.write(f"{statement};\\n")
            exported_files["schema"] = str(schema_file)
        
        # Export transformation summary
        summary_file = output_path / f"transformation_summary_{timestamp}.json"
        summary_data = {
            "total_entities": result.total_entities,
            "total_records": result.total_records,
            "total_nodes": result.total_nodes,
            "total_relationships": result.total_relationships,
            "overall_quality_score": result.overall_quality_score,
            "transformation_summary": result.transformation_summary,
            "entity_summaries": {
                entity_name: {
                    "total_records": entity_result.total_records,
                    "successful_transformations": entity_result.successful_transformations,
                    "failed_transformations": entity_result.failed_transformations,
                    "quality_score": entity_result.data_quality_metrics.overall_quality_score,
                    "nodes_created": len(entity_result.nodes),
                    "relationships_created": len(entity_result.relationships)
                }
                for entity_name, entity_result in result.entity_results.items()
            }
        }
        
        with open(summary_file, 'w', encoding='utf-8') as f:
            json.dump(summary_data, f, indent=2, default=str)
        exported_files["summary"] = str(summary_file)
        
        logger.info(f"Transformation results exported to {output_dir}")
        return exported_files
    
    def validate_schema_consistency(self) -> List[str]:
        """Validate consistency between all transformation components"""
        issues = []
        
        # Validate schema mapper
        schema_issues = self.schema_mapper.validate_schema()
        issues.extend(schema_issues)
        
        # Validate field mappings against schema
        for entity_name in self.config['d365']['entities']:
            entity_config = entity_name['name']
            field_mapping = self.field_mapper.get_entity_mapping(entity_config)
            node_schema = self.schema_mapper.get_node_schema(entity_config)
            
            if field_mapping and node_schema:
                # Check if all mapped fields exist in schema
                for mapping in field_mapping.field_mappings:
                    if mapping.target_property not in node_schema.properties:
                        issues.append(f"Field mapping {mapping.target_property} not found in schema for {entity_config}")
        
        return issues
    
    def get_transformation_statistics(self, result: GraphTransformationResult) -> Dict[str, Any]:
        """Get detailed transformation statistics"""
        
        stats = {
            "overview": {
                "total_entities": result.total_entities,
                "total_records": result.total_records,
                "total_nodes": result.total_nodes,
                "total_relationships": result.total_relationships,
                "overall_quality_score": result.overall_quality_score,
                "transformation_duration": result.transformation_summary.get("duration_seconds", 0)
            },
            "entity_breakdown": {},
            "quality_metrics": {
                "high_quality_entities": 0,
                "medium_quality_entities": 0,
                "low_quality_entities": 0
            },
            "relationship_statistics": self.relationship_builder.get_relationship_statistics(
                [rel for entity_result in result.entity_results.values() for rel in entity_result.relationships]
            )
        }
        
        # Calculate entity breakdown and quality metrics
        for entity_name, entity_result in result.entity_results.items():
            quality_score = entity_result.data_quality_metrics.overall_quality_score
            
            stats["entity_breakdown"][entity_name] = {
                "records_processed": entity_result.total_records,
                "successful_transformations": entity_result.successful_transformations,
                "failed_transformations": entity_result.failed_transformations,
                "success_rate": (entity_result.successful_transformations / entity_result.total_records * 100) if entity_result.total_records > 0 else 0,
                "quality_score": quality_score,
                "nodes_created": len(entity_result.nodes),
                "relationships_created": len(entity_result.relationships)
            }
            
            # Categorize quality
            if quality_score >= 80:
                stats["quality_metrics"]["high_quality_entities"] += 1
            elif quality_score >= 60:
                stats["quality_metrics"]["medium_quality_entities"] += 1
            else:
                stats["quality_metrics"]["low_quality_entities"] += 1
        
        return stats