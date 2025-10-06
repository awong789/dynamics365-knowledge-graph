"""
Graph Schema Mapper

This module handles mapping D365 entities to Neo4j graph schema including
node labels, properties, relationships, and constraints.
"""

from typing import Dict, List, Any, Optional, Tuple
from dataclasses import dataclass
from enum import Enum
import yaml
from pathlib import Path
from loguru import logger


class NodeType(Enum):
    """Enumeration of Neo4j node types based on D365 entities"""
    ACCOUNT = "Account"
    CONTACT = "Contact"
    LEAD = "Lead"
    OPPORTUNITY = "Opportunity"
    ORDER = "Order"
    INVOICE = "Invoice"
    EMAIL = "Email"
    PHONECALL = "PhoneCall"
    APPOINTMENT = "Appointment"
    NOTE = "Note"


class RelationshipType(Enum):
    """Enumeration of Neo4j relationship types"""
    WORKS_FOR = "WORKS_FOR"
    HAS_OPPORTUNITY = "HAS_OPPORTUNITY"
    GENERATED_ORDER = "GENERATED_ORDER"
    RESULTED_IN_INVOICE = "RESULTED_IN_INVOICE"
    REGARDING = "REGARDING"
    HAS_NOTE = "HAS_NOTE"
    CREATED_BY = "CREATED_BY"
    MODIFIED_BY = "MODIFIED_BY"
    ASSIGNED_TO = "ASSIGNED_TO"


@dataclass
class NodeSchema:
    """Schema definition for a Neo4j node"""
    label: str
    primary_key: str
    properties: Dict[str, str]  # property_name -> data_type
    required_properties: List[str]
    indexes: List[str]
    constraints: List[str]


@dataclass
class RelationshipSchema:
    """Schema definition for a Neo4j relationship"""
    type: str
    from_label: str
    to_label: str
    from_property: str
    to_property: str
    properties: Optional[Dict[str, str]] = None
    cardinality: str = "1:N"  # 1:1, 1:N, N:N


@dataclass
class GraphSchema:
    """Complete graph schema definition"""
    nodes: Dict[str, NodeSchema]
    relationships: List[RelationshipSchema]
    global_constraints: List[str]
    global_indexes: List[str]


class GraphSchemaMapper:
    """
    Maps D365 entities to Neo4j graph schema
    """
    
    def __init__(self, config_path: Optional[str] = None):
        """Initialize schema mapper with configuration"""
        self.config_path = config_path or "config.yaml"
        self.config = self._load_config()
        self.schema = self._build_graph_schema()
        logger.info("GraphSchemaMapper initialized")
    
    def _load_config(self) -> Dict[str, Any]:
        """Load configuration from YAML file"""
        config_file = Path(self.config_path)
        if not config_file.exists():
            raise FileNotFoundError(f"Configuration file not found: {self.config_path}")
        
        with open(config_file, 'r') as f:
            return yaml.safe_load(f)
    
    def _build_graph_schema(self) -> GraphSchema:
        """Build complete graph schema from configuration"""
        nodes = {}
        relationships = []
        
        # Build node schemas
        for entity_config in self.config['d365']['entities']:
            node_schema = self._create_node_schema(entity_config)
            nodes[node_schema.label] = node_schema
        
        # Build relationship schemas
        for rel_config in self.config['relationships']:
            rel_schema = self._create_relationship_schema(rel_config)
            relationships.append(rel_schema)
        
        # Global constraints and indexes
        global_constraints = self._extract_global_constraints()
        global_indexes = self._extract_global_indexes()
        
        return GraphSchema(
            nodes=nodes,
            relationships=relationships,
            global_constraints=global_constraints,
            global_indexes=global_indexes
        )
    
    def _create_node_schema(self, entity_config: Dict[str, Any]) -> NodeSchema:
        """Create node schema from entity configuration"""
        entity_name = entity_config['name']
        node_label = entity_config['node_label']
        primary_key = entity_config['primary_key']
        select_fields = entity_config['select_fields']
        
        # Map D365 field types to Neo4j property types
        properties = {}
        required_properties = [primary_key]
        
        for field in select_fields:
            data_type = self._infer_property_type(field, entity_name)
            properties[field] = data_type
            
            # Add to required if it's a key field
            if field.endswith('id') or field in ['name', 'fullname', 'subject']:
                if field not in required_properties:
                    required_properties.append(field)
        
        # Add computed properties
        computed_props = self._get_computed_properties(entity_name)
        properties.update(computed_props)
        
        # Indexes and constraints
        indexes = self._get_entity_indexes(node_label)
        constraints = self._get_entity_constraints(node_label)
        
        return NodeSchema(
            label=node_label,
            primary_key=primary_key,
            properties=properties,
            required_properties=required_properties,
            indexes=indexes,
            constraints=constraints
        )
    
    def _infer_property_type(self, field_name: str, entity_name: str) -> str:
        """Infer Neo4j property type from D365 field name"""
        # ID fields
        if field_name.endswith('id') or field_name.endswith('_value'):
            return 'STRING'
        
        # Date/time fields
        if any(date_suffix in field_name.lower() for date_suffix in ['createdon', 'modifiedon', 'date', 'time', 'start', 'end']):
            return 'DATETIME'
        
        # Numeric fields
        if any(num_field in field_name.lower() for num_field in ['amount', 'value', 'number', 'count', 'duration', 'probability']):
            return 'FLOAT'
        
        # Boolean fields  
        if any(bool_field in field_name.lower() for bool_field in ['is', 'has', 'can', 'status']):
            if 'status' in field_name.lower() and 'code' in field_name.lower():
                return 'INTEGER'  # Status codes are integers
            return 'BOOLEAN'
        
        # Code fields (usually integers)
        if field_name.endswith('code') or field_name.endswith('state'):
            return 'INTEGER'
        
        # Default to string
        return 'STRING'
    
    def _get_computed_properties(self, entity_name: str) -> Dict[str, str]:
        """Get computed properties that are added during transformation"""
        base_computed = {
            'entity_category': 'STRING',
            'record_type': 'STRING', 
            'data_quality_score': 'FLOAT',
            'display_name': 'STRING',
            'extraction_timestamp': 'DATETIME'
        }
        
        # Entity-specific computed properties
        entity_specific = {
            'account': {
                'location_summary': 'STRING',
                'primary_phone': 'STRING'
            },
            'contact': {
                'has_parent_account': 'BOOLEAN',
                'first_name_derived': 'STRING',
                'last_name_derived': 'STRING'
            },
            'lead': {
                'lead_quality_text': 'STRING',
                'lead_status_text': 'STRING',
                'business_type': 'STRING'
            },
            'opportunity': {
                'estimated_value_formatted': 'STRING',
                'probability_formatted': 'STRING',
                'deal_size_category': 'STRING',
                'probability_category': 'STRING',
                'state_text': 'STRING',
                'status_text': 'STRING'
            },
            'salesorder': {
                'total_amount_formatted': 'STRING',
                'order_size_category': 'STRING',
                'state_text': 'STRING'
            },
            'invoice': {
                'total_amount_formatted': 'STRING', 
                'invoice_size_category': 'STRING',
                'is_delivered': 'BOOLEAN',
                'state_text': 'STRING'
            },
            'email': {
                'activity_type': 'STRING',
                'has_sender': 'BOOLEAN',
                'has_recipient': 'BOOLEAN',
                'has_regarding': 'BOOLEAN',
                'state_text': 'STRING'
            },
            'phonecall': {
                'activity_type': 'STRING',
                'duration_formatted': 'STRING',
                'formatted_phone': 'STRING',
                'has_regarding': 'BOOLEAN',
                'state_text': 'STRING'
            },
            'appointment': {
                'activity_type': 'STRING',
                'has_schedule': 'BOOLEAN',
                'has_actuals': 'BOOLEAN',
                'appointment_completed': 'BOOLEAN',
                'has_regarding': 'BOOLEAN',
                'state_text': 'STRING'
            },
            'annotation': {
                'note_length': 'INTEGER',
                'note_size_category': 'STRING',
                'approximate_word_count': 'INTEGER',
                'has_parent_object': 'BOOLEAN',
                'parent_entity_type': 'STRING',
                'content_type': 'STRING'
            }
        }
        
        result = base_computed.copy()
        if entity_name in entity_specific:
            result.update(entity_specific[entity_name])
        
        return result
    
    def _create_relationship_schema(self, rel_config: Dict[str, Any]) -> RelationshipSchema:
        """Create relationship schema from configuration"""
        return RelationshipSchema(
            type=rel_config['name'],
            from_label=rel_config['from_label'], 
            to_label=rel_config['to_label'],
            from_property=rel_config['from_property'],
            to_property=rel_config['to_property'],
            properties={
                'created_at': 'DATETIME',
                'relationship_type': 'STRING'
            }
        )
    
    def _extract_global_constraints(self) -> List[str]:
        """Extract global constraints from configuration"""
        constraints = []
        
        if 'constraints' in self.config.get('neo4j', {}):
            for constraint in self.config['neo4j']['constraints']:
                constraint_def = f"CREATE CONSTRAINT {constraint['label']}_{constraint['property']}_unique FOR (n:{constraint['label']}) REQUIRE n.{constraint['property']} IS UNIQUE"
                constraints.append(constraint_def)
        
        return constraints
    
    def _extract_global_indexes(self) -> List[str]:
        """Extract global indexes from configuration"""
        indexes = []
        
        if 'indexes' in self.config.get('neo4j', {}):
            for index in self.config['neo4j']['indexes']:
                index_def = f"CREATE INDEX {index['label']}_{index['property']}_index FOR (n:{index['label']}) ON (n.{index['property']})"
                indexes.append(index_def)
        
        return indexes
    
    def _get_entity_indexes(self, node_label: str) -> List[str]:
        """Get indexes specific to an entity"""
        indexes = []
        
        if 'indexes' in self.config.get('neo4j', {}):
            for index in self.config['neo4j']['indexes']:
                if index['label'] == node_label:
                    indexes.append(index['property'])
        
        return indexes
    
    def _get_entity_constraints(self, node_label: str) -> List[str]:
        """Get constraints specific to an entity"""
        constraints = []
        
        if 'constraints' in self.config.get('neo4j', {}):
            for constraint in self.config['neo4j']['constraints']:
                if constraint['label'] == node_label:
                    constraints.append(f"{constraint['property']} IS UNIQUE")
        
        return constraints
    
    def get_node_schema(self, entity_name: str) -> Optional[NodeSchema]:
        """Get node schema for a specific entity"""
        # Map entity names to node labels
        entity_to_label = {
            'account': 'Account',
            'contact': 'Contact', 
            'lead': 'Lead',
            'opportunity': 'Opportunity',
            'salesorder': 'Order',
            'invoice': 'Invoice',
            'email': 'Email',
            'phonecall': 'PhoneCall',
            'appointment': 'Appointment',
            'annotation': 'Note'
        }
        
        label = entity_to_label.get(entity_name)
        return self.schema.nodes.get(label) if label else None
    
    def get_relationships_for_entity(self, entity_name: str) -> List[RelationshipSchema]:
        """Get all relationships involving a specific entity"""
        entity_to_label = {
            'account': 'Account',
            'contact': 'Contact',
            'lead': 'Lead', 
            'opportunity': 'Opportunity',
            'salesorder': 'Order',
            'invoice': 'Invoice',
            'email': 'Email',
            'phonecall': 'PhoneCall',
            'appointment': 'Appointment',
            'annotation': 'Note'
        }
        
        label = entity_to_label.get(entity_name)
        if not label:
            return []
        
        relationships = []
        for rel in self.schema.relationships:
            if rel.from_label == label or rel.to_label == label or rel.from_label == "*" or rel.to_label == "*":
                relationships.append(rel)
        
        return relationships
    
    def generate_cypher_schema(self) -> List[str]:
        """Generate Cypher statements to create the complete schema"""
        statements = []
        
        # Add constraints (must be created before indexes)
        statements.extend(self.schema.global_constraints)
        
        # Add indexes
        statements.extend(self.schema.global_indexes)
        
        # Add additional property indexes for computed properties
        for node_label, node_schema in self.schema.nodes.items():
            # Index on display_name for all nodes
            statements.append(f"CREATE INDEX {node_label}_display_name_index FOR (n:{node_label}) ON (n.display_name)")
            
            # Index on data_quality_score for all nodes
            statements.append(f"CREATE INDEX {node_label}_quality_score_index FOR (n:{node_label}) ON (n.data_quality_score)")
        
        return statements
    
    def validate_schema(self) -> List[str]:
        """Validate the schema for consistency"""
        issues = []
        
        # Check for missing node labels in relationships
        node_labels = set(self.schema.nodes.keys())
        for rel in self.schema.relationships:
            if rel.from_label != "*" and rel.from_label not in node_labels:
                issues.append(f"Relationship {rel.type} references unknown from_label: {rel.from_label}")
            
            if rel.to_label != "*" and rel.to_label not in node_labels:
                issues.append(f"Relationship {rel.type} references unknown to_label: {rel.to_label}")
        
        # Check for missing properties in relationships
        for rel in self.schema.relationships:
            if rel.from_label != "*":
                from_node = self.schema.nodes.get(rel.from_label)
                if from_node and rel.from_property not in from_node.properties:
                    issues.append(f"Relationship {rel.type} references unknown from_property: {rel.from_property}")
            
            if rel.to_label != "*":
                to_node = self.schema.nodes.get(rel.to_label)
                if to_node and rel.to_property not in to_node.properties:
                    issues.append(f"Relationship {rel.type} references unknown to_property: {rel.to_property}")
        
        return issues