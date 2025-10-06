"""
Relationship Builder for D365 Entity Relationships

This module handles building relationships between D365 entities
for Neo4j graph creation.
"""

from typing import Dict, List, Any, Optional, Tuple, Set
from dataclasses import dataclass
from datetime import datetime
from loguru import logger

from .schema_mapper import RelationshipSchema


@dataclass
class RelationshipRecord:
    """A relationship record to be created in Neo4j"""
    relationship_type: str
    from_id: str  # Changed to match loader expectations
    from_entity_type: str
    to_id: str    # Changed to match loader expectations
    to_entity_type: str
    field_name: Optional[str] = None  # Added for polymorphic support
    properties: Optional[Dict[str, Any]] = None
    created_at: Optional[str] = None
    source_entity: Optional[str] = None

    def __post_init__(self):
        if self.properties is None:
            self.properties = {}
        if self.created_at is None:
            self.created_at = datetime.now().isoformat()

    # Backward compatibility properties
    @property
    def from_node_id(self) -> str:
        return self.from_id

    @property
    def from_node_label(self) -> str:
        return self.from_entity_type

    @property
    def to_node_id(self) -> str:
        return self.to_id

    @property
    def to_node_label(self) -> str:
        return self.to_entity_type


@dataclass
class RelationshipValidation:
    """Validation result for a relationship"""
    is_valid: bool
    errors: List[str]
    warnings: List[str]


class RelationshipBuilder:
    """
    Builds relationships between D365 entities for Neo4j graph
    """
    
    def __init__(self, config: Dict[str, Any], schema_mapper=None):
        """Initialize relationship builder"""
        self.config = config
        self.schema_mapper = schema_mapper
        self.relationship_configs = self._load_relationship_configs()
        self.entity_id_cache = {}  # Cache for entity IDs by type
        logger.info("RelationshipBuilder initialized")
    
    def _load_relationship_configs(self) -> List[Dict[str, Any]]:
        """Load relationship configurations from config"""
        return self.config.get('relationships', [])
    
    def build_relationships_for_entity(
        self, 
        entity_name: str, 
        records: List[Dict[str, Any]],
        all_entity_data: Optional[Dict[str, List[Dict[str, Any]]]] = None
    ) -> List[RelationshipRecord]:
        """Build all relationships for an entity's records"""
        relationships = []
        
        logger.info(f"Building relationships for {entity_name} ({len(records)} records)")
        
        for record in records:
            entity_relationships = self._build_relationships_for_record(
                entity_name, record, all_entity_data
            )
            relationships.extend(entity_relationships)
        
        logger.info(f"Built {len(relationships)} relationships for {entity_name}")
        return relationships
    
    def _build_relationships_for_record(
        self,
        entity_name: str,
        record: Dict[str, Any],
        all_entity_data: Optional[Dict[str, List[Dict[str, Any]]]] = None
    ) -> List[RelationshipRecord]:
        """Build relationships for a single entity record"""
        relationships = []
        
        for rel_config in self.relationship_configs:
            # Check if this relationship applies to the current entity
            if self._relationship_applies_to_entity(rel_config, entity_name):
                relationship = self._build_single_relationship(
                    rel_config, entity_name, record, all_entity_data
                )
                if relationship:
                    relationships.append(relationship)

        # Handle special ActivityParty relationships
        if entity_name == 'activityparty':
            activity_party_relationships = self._build_activityparty_relationships(record, all_entity_data)
            relationships.extend(activity_party_relationships)

        return relationships
    
    def _relationship_applies_to_entity(
        self, 
        rel_config: Dict[str, Any], 
        entity_name: str
    ) -> bool:
        """Check if a relationship configuration applies to the given entity"""
        # Map entity names to node labels
        entity_to_label = self._get_entity_to_label_mapping()
        node_label = entity_to_label.get(entity_name)
        
        if not node_label:
            return False
        
        from_label = rel_config.get('from_label')
        to_label = rel_config.get('to_label')
        
        # Check if entity can be the source of this relationship
        if from_label == node_label or from_label == "*":
            return True
        
        # Check if entity can be the target of this relationship
        if to_label == node_label or to_label == "*":
            return True
        
        return False
    
    def _build_single_relationship(
        self,
        rel_config: Dict[str, Any],
        entity_name: str,
        record: Dict[str, Any],
        all_entity_data: Optional[Dict[str, List[Dict[str, Any]]]] = None
    ) -> Optional[RelationshipRecord]:
        """Build a single relationship from configuration"""
        
        entity_to_label = self._get_entity_to_label_mapping()
        node_label = entity_to_label.get(entity_name)
        
        from_label = rel_config.get('from_label')
        to_label = rel_config.get('to_label')
        from_property = rel_config.get('from_property')
        to_property = rel_config.get('to_property')
        relationship_type = rel_config.get('name')
        
        # Determine if current entity is source or target
        if from_label == node_label or from_label == "*":
            # Current entity is the source
            from_id = record.get(self._get_primary_key_for_entity(entity_name))
            from_node_label = node_label
            
            # Get target ID from the source record
            if from_property in record:
                to_id = record.get(from_property)
                target_label = self._resolve_target_label(to_label, record, from_property)
                
                if to_id and target_label:
                    return RelationshipRecord(
                        relationship_type=relationship_type,
                        from_node_id=str(from_id),
                        from_node_label=from_node_label,
                        to_node_id=str(to_id),
                        to_node_label=target_label,
                        properties=self._build_relationship_properties(rel_config, record),
                        created_at=datetime.utcnow().isoformat() + 'Z',
                        source_entity=entity_name
                    )
        
        elif to_label == node_label or to_label == "*":
            # Current entity is the target
            to_id = record.get(self._get_primary_key_for_entity(entity_name))
            to_node_label = node_label
            
            # For reverse relationships, we need to find the source entities
            # This is more complex and might require cross-entity lookups
            if all_entity_data:
                source_relationships = self._find_reverse_relationships(
                    rel_config, entity_name, record, all_entity_data
                )
                return source_relationships  # This would return multiple relationships
        
        return None
    
    def _resolve_target_label(
        self, 
        to_label: str, 
        record: Dict[str, Any], 
        reference_field: str
    ) -> Optional[str]:
        """Resolve the target label for polymorphic relationships"""
        
        if to_label != "*":
            return to_label
        
        # For polymorphic relationships (like regardingobjectid), 
        # we need to determine the target entity type
        
        # Check if there's a type field that indicates the target entity
        type_field = reference_field.replace('id', 'typecode')
        if type_field in record:
            entity_type_code = record.get(type_field)
            return self._map_entity_type_code_to_label(entity_type_code)
        
        # Check for entity-specific regarding fields
        if 'regarding' in reference_field.lower():
            # Try to infer from the ID format or other context
            regarding_id = record.get(reference_field)
            if regarding_id:
                # This is a simplified approach - in practice, you might need
                # more sophisticated logic to determine the entity type
                return self._infer_entity_type_from_id(regarding_id)
        
        # Default mapping for common reference fields
        reference_mappings = {
            'customerid': 'Account',  # Usually points to Account
            'parentcustomerid': 'Account',
            '_parentcustomerid_value': 'Account',
            'regardingobjectid': 'Account',  # Default to Account if can't determine
            'objectid': None  # Will be determined by context
        }
        
        return reference_mappings.get(reference_field)
    
    def _map_entity_type_code_to_label(self, type_code: Any) -> Optional[str]:
        """Map D365 entity type code to Neo4j node label"""
        if not type_code:
            return None
        
        # D365 entity type codes mapping
        type_code_mapping = {
            1: 'Account',
            2: 'Contact',
            4: 'Lead',
            3: 'Opportunity',
            1088: 'Order',  # salesorder
            1090: 'Invoice',
            4202: 'Email',
            4210: 'PhoneCall',
            4201: 'Appointment',
            5: 'Note'  # annotation
        }
        
        try:
            code = int(type_code)
            return type_code_mapping.get(code)
        except (ValueError, TypeError):
            return None
    
    def _infer_entity_type_from_id(self, entity_id: str) -> Optional[str]:
        """Infer entity type from ID format (simplified approach)"""
        if not entity_id:
            return None
        
        # This is a simplified approach - in practice, you might need
        # to query the source system or use more sophisticated logic
        # For now, we'll default to Account for unknown IDs
        return 'Account'
    
    def _find_reverse_relationships(
        self,
        rel_config: Dict[str, Any],
        target_entity: str,
        target_record: Dict[str, Any],
        all_entity_data: Dict[str, List[Dict[str, Any]]]
    ) -> List[RelationshipRecord]:
        """Find relationships where current entity is the target"""
        relationships = []
        
        from_label = rel_config.get('from_label')
        from_property = rel_config.get('from_property')
        to_property = rel_config.get('to_property')
        relationship_type = rel_config.get('name')
        
        target_id = target_record.get(self._get_primary_key_for_entity(target_entity))
        
        # Find source entities that reference this target
        for source_entity_name, source_records in all_entity_data.items():
            source_label = self._get_entity_to_label_mapping().get(source_entity_name)
            
            if from_label == "*" or from_label == source_label:
                for source_record in source_records:
                    reference_value = source_record.get(from_property)
                    if reference_value == target_id:
                        source_id = source_record.get(self._get_primary_key_for_entity(source_entity_name))
                        
                        if source_id:
                            relationships.append(RelationshipRecord(
                                relationship_type=relationship_type,
                                from_node_id=str(source_id),
                                from_node_label=source_label,
                                to_node_id=str(target_id),
                                to_node_label=self._get_entity_to_label_mapping().get(target_entity),
                                properties=self._build_relationship_properties(rel_config, source_record),
                                created_at=datetime.utcnow().isoformat() + 'Z',
                                source_entity=source_entity_name
                            ))
        
        return relationships
    
    def _build_relationship_properties(
        self, 
        rel_config: Dict[str, Any], 
        source_record: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Build properties for the relationship"""
        properties = {
            'created_at': datetime.utcnow().isoformat() + 'Z',
            'relationship_type': rel_config.get('name'),
            'source_system': 'D365'
        }
        
        # Add any additional properties from configuration
        if 'properties' in rel_config:
            properties.update(rel_config['properties'])
        
        # Add contextual properties from source record
        if 'createdon' in source_record:
            properties['source_created_at'] = source_record['createdon']
        
        if 'modifiedon' in source_record:
            properties['source_modified_at'] = source_record['modifiedon']
        
        return properties
    
    def _get_entity_to_label_mapping(self) -> Dict[str, str]:
        """Get mapping from entity names to node labels"""
        return {
            'account': 'Account',
            'contact': 'Contact',
            'lead': 'Lead',
            'opportunity': 'Opportunity',
            'salesorder': 'Order',
            'invoice': 'Invoice',
            'email': 'Email',
            'phonecall': 'PhoneCall',
            'appointment': 'Appointment',
            'activityparty': 'ActivityParty',
            'annotation': 'Note'
        }
    
    def _get_primary_key_for_entity(self, entity_name: str) -> str:
        """Get primary key field name for an entity"""
        primary_keys = {
            'account': 'accountid',
            'contact': 'contactid',
            'lead': 'leadid',
            'opportunity': 'opportunityid',
            'salesorder': 'salesorderid',
            'invoice': 'invoiceid',
            'email': 'activityid',
            'phonecall': 'activityid',
            'appointment': 'activityid',
            'activityparty': 'activitypartyid',
            'annotation': 'annotationid'
        }
        return primary_keys.get(entity_name, f"{entity_name}id")
    
    def validate_relationship(self, relationship: RelationshipRecord) -> RelationshipValidation:
        """Validate a relationship record"""
        errors = []
        warnings = []
        
        # Check required fields
        if not relationship.from_node_id:
            errors.append("Missing from_node_id")
        
        if not relationship.to_node_id:
            errors.append("Missing to_node_id")
        
        if not relationship.relationship_type:
            errors.append("Missing relationship_type")
        
        if not relationship.from_node_label:
            errors.append("Missing from_node_label")
        
        if not relationship.to_node_label:
            errors.append("Missing to_node_label")
        
        # Check for self-references
        if (relationship.from_node_id == relationship.to_node_id and 
            relationship.from_node_label == relationship.to_node_label):
            warnings.append("Self-referencing relationship detected")
        
        # Validate relationship type against schema
        if self.schema_mapper:
            valid_types = {rel.type for rel in self.schema_mapper.schema.relationships}
            if relationship.relationship_type not in valid_types:
                warnings.append(f"Relationship type '{relationship.relationship_type}' not in schema")
        
        return RelationshipValidation(
            is_valid=len(errors) == 0,
            errors=errors,
            warnings=warnings
        )
    
    def deduplicate_relationships(self, relationships: List[RelationshipRecord]) -> List[RelationshipRecord]:
        """Remove duplicate relationships"""
        seen = set()
        deduplicated = []
        
        for rel in relationships:
            # Create a unique key for the relationship
            key = (
                rel.relationship_type,
                rel.from_node_id,
                rel.from_node_label,
                rel.to_node_id,
                rel.to_node_label
            )
            
            if key not in seen:
                seen.add(key)
                deduplicated.append(rel)
        
        logger.info(f"Deduplicated {len(relationships) - len(deduplicated)} relationships")
        return deduplicated
    
    def get_relationship_statistics(self, relationships: List[RelationshipRecord]) -> Dict[str, Any]:
        """Get statistics about the relationships"""
        if not relationships:
            return {}
        
        stats = {
            'total_relationships': len(relationships),
            'by_type': {},
            'by_source_label': {},
            'by_target_label': {},
            'by_source_entity': {}
        }
        
        for rel in relationships:
            # Count by type
            stats['by_type'][rel.relationship_type] = stats['by_type'].get(rel.relationship_type, 0) + 1
            
            # Count by source label
            stats['by_source_label'][rel.from_node_label] = stats['by_source_label'].get(rel.from_node_label, 0) + 1
            
            # Count by target label
            stats['by_target_label'][rel.to_node_label] = stats['by_target_label'].get(rel.to_node_label, 0) + 1
            
            # Count by source entity
            stats['by_source_entity'][rel.source_entity] = stats['by_source_entity'].get(rel.source_entity, 0) + 1
        
        return stats

    def _build_activityparty_relationships(
        self,
        activityparty_record: Dict[str, Any],
        all_entity_data: Optional[Dict[str, List[Dict[str, Any]]]] = None
    ) -> List[RelationshipRecord]:
        """Build relationships for ActivityParty records"""
        relationships = []

        activity_id = activityparty_record.get('activity_id') or activityparty_record.get('_activityid_value')
        party_id = activityparty_record.get('party_id') or activityparty_record.get('_partyid_value')
        participation_type = activityparty_record.get('participation_type', 'Unknown')
        participation_type_id = activityparty_record.get('participation_type_id', 0)

        if not activity_id or not party_id:
            logger.warning(f"ActivityParty record missing required IDs: activity_id={activity_id}, party_id={party_id}")
            return relationships

        # Determine relationship type based on participation
        if participation_type_id == 1:  # Sender
            rel_type = "SENT"
            # Party -> Activity (Person SENT Email)
            relationships.append(RelationshipRecord(
                relationship_type=rel_type,
                from_id=str(party_id),
                from_entity_type=self._infer_party_entity_type(party_id),
                to_id=str(activity_id),
                to_entity_type=self._infer_activity_entity_type(activity_id),
                field_name="activityparty_sender",
                properties={
                    'participation_type': participation_type,
                    'participation_type_id': participation_type_id,
                    'address_used': activityparty_record.get('address_formatted', ''),
                    'source_system': 'D365'
                },
                source_entity='activityparty'
            ))

        elif participation_type_id in [2, 3, 4]:  # To, CC, BCC recipients
            rel_type = "RECEIVED"
            # Activity -> Party (Email RECEIVED BY Person)
            relationships.append(RelationshipRecord(
                relationship_type=rel_type,
                from_id=str(activity_id),
                from_entity_type=self._infer_activity_entity_type(activity_id),
                to_id=str(party_id),
                to_entity_type=self._infer_party_entity_type(party_id),
                field_name="activityparty_recipient",
                properties={
                    'participation_type': participation_type,
                    'participation_type_id': participation_type_id,
                    'address_used': activityparty_record.get('address_formatted', ''),
                    'source_system': 'D365'
                },
                source_entity='activityparty'
            ))

        elif participation_type_id in [5, 6]:  # Required/Optional Attendee
            rel_type = "ATTENDED" if participation_type_id == 5 else "INVITED_TO"
            # Party -> Activity (Person ATTENDED Appointment)
            relationships.append(RelationshipRecord(
                relationship_type=rel_type,
                from_id=str(party_id),
                from_entity_type=self._infer_party_entity_type(party_id),
                to_id=str(activity_id),
                to_entity_type=self._infer_activity_entity_type(activity_id),
                field_name="activityparty_attendee",
                properties={
                    'participation_type': participation_type,
                    'participation_type_id': participation_type_id,
                    'attendee_type': 'Required' if participation_type_id == 5 else 'Optional',
                    'source_system': 'D365'
                },
                source_entity='activityparty'
            ))

        elif participation_type_id == 7:  # Organizer
            rel_type = "ORGANIZED"
            # Party -> Activity (Person ORGANIZED Appointment)
            relationships.append(RelationshipRecord(
                relationship_type=rel_type,
                from_id=str(party_id),
                from_entity_type=self._infer_party_entity_type(party_id),
                to_id=str(activity_id),
                to_entity_type=self._infer_activity_entity_type(activity_id),
                field_name="activityparty_organizer",
                properties={
                    'participation_type': participation_type,
                    'participation_type_id': participation_type_id,
                    'source_system': 'D365'
                },
                source_entity='activityparty'
            ))

        return relationships

    def _infer_party_entity_type(self, party_id: str) -> str:
        """Infer the entity type of a party (person/organization)"""
        # In a real implementation, you might cache entity types or use
        # additional data to determine if this is a Contact, Account, etc.
        # For now, we'll default to Contact for individuals
        return "Contact"

    def _infer_activity_entity_type(self, activity_id: str) -> str:
        """Infer the entity type of an activity"""
        # In a real implementation, you might use the activity type
        # information or cache to determine Email vs PhoneCall vs Appointment
        # For now, we'll use a generic Activity type
        return "Email"  # Default to Email, could be enhanced with actual lookup