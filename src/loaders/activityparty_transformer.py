"""
ActivityParty to Relationship Transformer

Transforms ActivityParty records into direct relationships between activities and participants.
ActivityParty is a junction table in D365 that shouldn't be represented as nodes in Neo4j.
Instead, we create typed relationships based on participationtypemask.
"""

from typing import List, Dict, Any, Optional
from loguru import logger

from ..transformers.relationship_builder import RelationshipRecord
from .activity_id_mapper import ActivityIdMapper


class ActivityPartyTransformer:
    """
    Transforms ActivityParty records into direct Activity-Participant relationships.

    Example:
        ActivityParty record with:
        - activityid = email123
        - partyid = contact456
        - participationtypemask = 2 (ToRecipient)

        Becomes:
        Email(email123) -[SENT_TO]-> Contact(contact456)
    """

    def __init__(self, activity_mapper: Optional[ActivityIdMapper] = None):
        """
        Initialize with participation type to relationship type mappings

        Args:
            activity_mapper: Optional mapper to resolve activitypointer IDs to specific types
        """
        self.activity_mapper = activity_mapper

        # Map D365 participationtypemask to Neo4j relationship types
        self.participation_type_mapping = {
            1: 'SENT_BY',           # Sender/From
            2: 'SENT_TO',           # ToRecipient
            3: 'CC',                # CCRecipient
            4: 'BCC',               # BCCRecipient
            5: 'REQUIRED_ATTENDEE', # RequiredAttendee
            6: 'OPTIONAL_ATTENDEE', # OptionalAttendee
            7: 'ORGANIZED_BY',      # Organizer
            8: 'REGARDING',         # Regarding/Related To
            9: 'OWNED_BY',          # Owner
            10: 'RESOURCE',         # Resource (equipment/room)
            11: 'CUSTOMER'          # Customer
        }

        # Activity types that should be reversed (participant -> activity)
        # e.g., Contact -[SENT]-> Email (instead of Email -[SENT_BY]-> Contact)
        self.reverse_for_types = {1, 7, 9}  # Sender, Organizer, Owner

    def transform_activityparty_records(
        self,
        activityparty_records: List[Dict[str, Any]]
    ) -> List[RelationshipRecord]:
        """
        Transform ActivityParty records into relationship records.

        Args:
            activityparty_records: List of ActivityParty node dictionaries

        Returns:
            List of RelationshipRecord objects for activity-participant relationships
        """
        relationships = []

        for record in activityparty_records:
            rel = self._transform_single_record(record)
            if rel:
                relationships.append(rel)

        logger.info(f"Transformed {len(relationships)} ActivityParty records into relationships")
        return relationships

    def _transform_single_record(self, record: Dict[str, Any]) -> Optional[RelationshipRecord]:
        """Transform a single ActivityParty record into a relationship"""

        # Get activity ID and type
        activity_id = record.get('_activityid_value')
        activity_type = record.get('_activityid_value@entitytype')

        if not activity_id or not activity_type:
            logger.debug("ActivityParty record missing activity information")
            return None

        # Resolve activitypointer to specific type if mapper is available
        if activity_type == 'activitypointer' and self.activity_mapper:
            resolved_type = self.activity_mapper.resolve_activity_type(activity_id)
            if resolved_type != 'activitypointer':
                activity_type = resolved_type
                logger.debug(f"Resolved activitypointer {activity_id} to {activity_type}")
            else:
                # Can't resolve - skip this relationship
                logger.debug(f"Cannot resolve activitypointer {activity_id} to specific type - skipping")
                return None

        # Get party (participant) ID and type
        party_id = record.get('_partyid_value')
        party_type = record.get('_partyid_value@entitytype')

        if not party_id or not party_type:
            logger.debug("ActivityParty record missing party information")
            return None

        # Get participation type mask
        participation_mask = record.get('participationtypemask')
        if participation_mask is None:
            logger.debug("ActivityParty record missing participationtypemask")
            return None

        # Map participation type to relationship type
        relationship_type = self.participation_type_mapping.get(
            participation_mask,
            f'PARTICIPATES_AS_{participation_mask}'  # Fallback for unknown types
        )

        # Build relationship properties
        properties = {
            'participation_type_mask': participation_mask
        }

        # Add address if present (email address, etc.)
        if record.get('addressused'):
            properties['address_used'] = record['addressused']

        # Determine direction based on participation type
        reverse = participation_mask in self.reverse_for_types

        if reverse:
            # Participant -> Activity (e.g., Contact -[SENT]-> Email)
            return RelationshipRecord(
                from_entity_type=party_type,
                from_id=party_id,
                to_entity_type=activity_type,
                to_id=activity_id,
                relationship_type=relationship_type,
                properties=properties,
                source_entity='activityparty'
            )
        else:
            # Activity -> Participant (e.g., Email -[SENT_TO]-> Contact)
            return RelationshipRecord(
                from_entity_type=activity_type,
                from_id=activity_id,
                to_entity_type=party_type,
                to_id=party_id,
                relationship_type=relationship_type,
                properties=properties,
                source_entity='activityparty'
            )

    def should_skip_activityparty_nodes(self) -> bool:
        """ActivityParty records should not be created as nodes"""
        return True
