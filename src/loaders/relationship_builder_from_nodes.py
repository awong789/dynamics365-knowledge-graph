"""
Relationship Builder from Nodes

This module builds D365 relationships by analyzing lookup fields in loaded nodes.
It extracts relationship information from node properties and creates RelationshipRecord objects
for the RelationshipLoader to process.
"""

from typing import Dict, List, Any, Optional, Set, Tuple
from dataclasses import dataclass
from loguru import logger

from ..transformers.relationship_builder import RelationshipRecord


@dataclass
class RelationshipMapping:
    """Defines how to map a lookup field to a relationship"""
    source_field: str  # e.g., "_customerid_value"
    relationship_type: str  # e.g., "HAS_CUSTOMER"
    target_entity_field: str  # e.g., "_customerid_value@entitytype"
    reverse: bool = False  # If True, create target->source instead of source->target


class NodeRelationshipBuilder:
    """
    Builds relationships from node data by analyzing lookup fields and entity types.
    Converts D365 lookup references into Neo4j relationships.
    """

    def __init__(self):
        """Initialize relationship builder with D365 lookup field mappings"""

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
            'activityparty': 'ActivityParty'
        }

        # Define relationship mappings for each entity type
        self.relationship_mappings: Dict[str, List[RelationshipMapping]] = {
            'Contact': [
                RelationshipMapping(
                    source_field='_parentcustomerid_value',
                    relationship_type='WORKS_FOR',
                    target_entity_field='_parentcustomerid_value@entitytype'
                )
            ],
            'Opportunity': [
                RelationshipMapping(
                    source_field='_customerid_value',
                    relationship_type='HAS_CUSTOMER',
                    target_entity_field='_customerid_value@entitytype'
                )
            ],
            'Order': [
                RelationshipMapping(
                    source_field='_customerid_value',
                    relationship_type='HAS_CUSTOMER',
                    target_entity_field='_customerid_value@entitytype'
                )
            ],
            'Invoice': [
                RelationshipMapping(
                    source_field='_customerid_value',
                    relationship_type='HAS_CUSTOMER',
                    target_entity_field='_customerid_value@entitytype'
                )
            ],
            'Email': [
                # Email activities have regardingobjectid lookup
                # Will be handled separately with activity-specific logic
            ],
            'PhoneCall': [
                # PhoneCall activities have regardingobjectid lookup
            ],
            'Appointment': [
                # Appointment activities have regardingobjectid lookup
            ],
            'Note': [
                RelationshipMapping(
                    source_field='_objectid_value',
                    relationship_type='ANNOTATES',
                    target_entity_field='_objectid_value@entitytype'
                )
            ],
            'ActivityParty': [
                RelationshipMapping(
                    source_field='_activityid_value',
                    relationship_type='PARTICIPATES_IN',
                    target_entity_field='_activityid_value@entitytype',
                    reverse=True  # Activity -> ActivityParty
                ),
                RelationshipMapping(
                    source_field='_partyid_value',
                    relationship_type='HAS_PARTICIPANT',
                    target_entity_field='_partyid_value@entitytype',
                    reverse=True  # Contact/Account -> ActivityParty
                )
            ]
        }

    def build_relationships_from_nodes(self, nodes: List[Dict[str, Any]]) -> List[RelationshipRecord]:
        """
        Build relationship records from a list of nodes by analyzing their lookup fields.

        Args:
            nodes: List of node dictionaries with lookup fields

        Returns:
            List of RelationshipRecord objects ready for loading
        """
        relationships = []

        for node in nodes:
            entity_label = node.get('entity_type')  # Neo4j label (e.g., "Contact", "ActivityParty")
            if not entity_label:
                continue

            # Get relationship mappings for this entity type
            mappings = self.relationship_mappings.get(entity_label, [])

            for mapping in mappings:
                # Check if this node has the source lookup field
                lookup_value = node.get(mapping.source_field)
                if not lookup_value:
                    continue

                # Get the target entity type from metadata (lowercase D365 entity name)
                target_d365_entity = node.get(mapping.target_entity_field)
                if not target_d365_entity:
                    logger.debug(f"No entity type metadata for {mapping.source_field} in {entity_label}")
                    continue

                # Get source node ID (primary key)
                source_id = self._get_primary_key_value(node, entity_label)
                if not source_id:
                    continue

                # Get the D365 entity type for source (lowercase)
                # Convert Neo4j label back to D365 entity type
                label_to_entity = {v: k for k, v in self.entity_to_label_mapping.items()}
                source_d365_entity = label_to_entity.get(entity_label, entity_label.lower())

                # Create relationship record using D365 entity types (lowercase)
                if mapping.reverse:
                    # Reverse: target -> source
                    rel = RelationshipRecord(
                        from_entity_type=target_d365_entity,
                        from_id=lookup_value,
                        to_entity_type=source_d365_entity,
                        to_id=source_id,
                        relationship_type=mapping.relationship_type,
                        properties=self._extract_relationship_properties(node, mapping)
                    )
                else:
                    # Normal: source -> target
                    rel = RelationshipRecord(
                        from_entity_type=source_d365_entity,
                        from_id=source_id,
                        to_entity_type=target_d365_entity,
                        to_id=lookup_value,
                        relationship_type=mapping.relationship_type,
                        properties=self._extract_relationship_properties(node, mapping)
                    )

                relationships.append(rel)
                logger.debug(f"Built relationship: {rel.from_entity_type}:{rel.from_id} "
                           f"-[{rel.relationship_type}]-> {rel.to_entity_type}:{rel.to_id}")

        logger.info(f"Built {len(relationships)} relationships from {len(nodes)} nodes")
        return relationships

    def _get_primary_key_value(self, node: Dict[str, Any], entity_type: str) -> Optional[str]:
        """Get the primary key value for a node based on entity type"""
        # Map entity type to primary key field name
        pk_mapping = {
            'Account': 'accountid',
            'Contact': 'contactid',
            'Lead': 'leadid',
            'Opportunity': 'opportunityid',
            'Order': 'salesorderid',
            'Invoice': 'invoiceid',
            'Email': 'activityid',
            'PhoneCall': 'activityid',
            'Appointment': 'activityid',
            'Note': 'annotationid',
            'ActivityParty': 'activitypartyid'
        }

        pk_field = pk_mapping.get(entity_type)
        if not pk_field:
            logger.warning(f"Unknown primary key field for entity type: {entity_type}")
            return None

        return node.get(pk_field)

    def _extract_relationship_properties(self, node: Dict[str, Any],
                                        mapping: RelationshipMapping) -> Dict[str, Any]:
        """Extract properties to attach to the relationship"""
        properties = {}

        # Add timestamps if available
        if 'createdon' in node:
            properties['created_on'] = node['createdon']
        if 'modifiedon' in node:
            properties['modified_on'] = node['modifiedon']

        # For ActivityParty relationships, add participation type
        if node.get('entity_type') == 'ActivityParty' and 'participationtypemask' in node:
            properties['participation_type'] = self._map_participation_type(node['participationtypemask'])

        return properties

    def _map_participation_type(self, type_mask: int) -> str:
        """Map D365 participation type mask to readable string"""
        type_mapping = {
            1: 'Sender',
            2: 'To Recipient',
            3: 'CC Recipient',
            4: 'BCC Recipient',
            5: 'Required Attendee',
            6: 'Optional Attendee',
            7: 'Organizer',
            8: 'Regarding',
            9: 'Owner',
            10: 'Resource',
            11: 'Customer'
        }
        return type_mapping.get(type_mask, f'Type{type_mask}')
