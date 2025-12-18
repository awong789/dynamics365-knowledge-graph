"""
ActivityParty Entity Extractor

This module handles extraction of ActivityParty entities from D365 Dataverse.
ActivityParty represents the participants (from/to) in activity entities like
Email, PhoneCall, and Appointment.
"""

from typing import Dict, Any, Optional
from loguru import logger

from .base import BaseExtractor
from .client import D365Client
from ..utils.file_manager import FileManager


# Participation type mapping based on D365 schema
PARTICIPATION_TYPES = {
    1: "Sender",           # From
    2: "ToRecipient",      # To
    3: "CCRecipient",      # CC
    4: "BCCRecipient",     # BCC
    5: "RequiredAttendee", # Required (appointments)
    6: "OptionalAttendee", # Optional (appointments)
    7: "Organizer",        # Organizer (appointments)
    8: "Regarding",        # Regarding
    9: "Owner",            # Owner
    10: "Resource"         # Resource
}


class ActivityPartyExtractor(BaseExtractor):
    """Extractor for D365 ActivityParty entities"""

    def __init__(self, client: Optional[D365Client] = None, config: Optional[Dict[str, Any]] = None,
                 file_manager: Optional[FileManager] = None):
        """Initialize ActivityParty extractor"""
        super().__init__(client, config, file_manager)
        logger.info("ActivityPartyExtractor initialized")

    def get_entity_name(self) -> str:
        """Return the D365 entity name"""
        return "activityparty"

    def apply_custom_transformations(
        self,
        transformed_record: Dict[str, Any],
        original_record: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Apply ActivityParty-specific transformations"""

        transformed_record['entity_category'] = 'Activity'
        transformed_record['activity_type'] = 'ActivityParty'

        # Parse participation type
        participation_mask = transformed_record.get('participationtypemask')
        if participation_mask is not None:
            try:
                participation_type_id = int(participation_mask)
                participation_type_name = PARTICIPATION_TYPES.get(participation_type_id, 'Unknown')
                transformed_record['participation_type'] = participation_type_name
                transformed_record['participation_type_id'] = participation_type_id

                # Set convenience flags for common types
                transformed_record['is_sender'] = participation_type_id == 1
                transformed_record['is_recipient'] = participation_type_id in [2, 3, 4]  # To, CC, BCC
                transformed_record['is_attendee'] = participation_type_id in [5, 6]  # Required, Optional
                transformed_record['is_organizer'] = participation_type_id == 7

            except (ValueError, TypeError):
                transformed_record['participation_type'] = 'Unknown'
                transformed_record['participation_type_id'] = participation_mask
                transformed_record['is_sender'] = False
                transformed_record['is_recipient'] = False
                transformed_record['is_attendee'] = False
                transformed_record['is_organizer'] = False
        else:
            transformed_record['participation_type'] = 'Unknown'
            transformed_record['is_sender'] = False
            transformed_record['is_recipient'] = False
            transformed_record['is_attendee'] = False
            transformed_record['is_organizer'] = False

        # Handle activity reference
        activity_id = transformed_record.get('_activityid_value')
        if activity_id:
            transformed_record['activity_id'] = activity_id
            transformed_record['has_activity'] = True
        else:
            transformed_record['has_activity'] = False

        # Handle party reference (the person/entity participating)
        party_id = transformed_record.get('_partyid_value')
        if party_id:
            transformed_record['party_id'] = party_id
            transformed_record['has_party'] = True
        else:
            transformed_record['has_party'] = False

        # Handle address used (email address or phone number)
        address_used = transformed_record.get('addressused')
        if address_used:
            address_used = str(address_used).strip()
            transformed_record['address_formatted'] = address_used
            # Detect address type
            if '@' in address_used:
                transformed_record['address_type'] = 'Email'
                transformed_record['is_email_address'] = True
                transformed_record['is_phone_number'] = False
            elif any(char.isdigit() for char in address_used):
                transformed_record['address_type'] = 'Phone'
                transformed_record['is_email_address'] = False
                transformed_record['is_phone_number'] = True
                # Format phone number
                transformed_record['formatted_phone'] = self._format_phone_number(address_used)
            else:
                transformed_record['address_type'] = 'Other'
                transformed_record['is_email_address'] = False
                transformed_record['is_phone_number'] = False
        else:
            transformed_record['address_type'] = 'Unknown'
            transformed_record['is_email_address'] = False
            transformed_record['is_phone_number'] = False

        # Create display name
        party_name = transformed_record.get('party_id', 'Unknown Party')
        participation_type = transformed_record.get('participation_type', 'Unknown')
        address = transformed_record.get('address_formatted', '')

        if address:
            transformed_record['display_name'] = f"{participation_type}: {address}"
        else:
            transformed_record['display_name'] = f"{participation_type}: {party_name}"

        transformed_record['record_type'] = 'ActivityParty'

        quality_score = self._calculate_data_quality_score(transformed_record)
        transformed_record['data_quality_score'] = quality_score

        return transformed_record

    def _format_phone_number(self, phone: str) -> str:
        """Format phone number for better readability"""
        if not phone:
            return phone

        # Remove non-digit characters except + at the beginning
        digits_only = ''.join(char for char in phone if char.isdigit() or (char == '+' and phone.index(char) == 0))

        # Handle US phone numbers (10 digits or 11 with country code)
        if digits_only.startswith('+1') and len(digits_only) == 12:
            # +1 (XXX) XXX-XXXX
            return f"+1 ({digits_only[2:5]}) {digits_only[5:8]}-{digits_only[8:12]}"
        elif len(digits_only) == 10:
            # (XXX) XXX-XXXX
            return f"({digits_only[:3]}) {digits_only[3:6]}-{digits_only[6:]}"
        elif len(digits_only) == 11 and digits_only.startswith('1'):
            # 1 (XXX) XXX-XXXX
            return f"1 ({digits_only[1:4]}) {digits_only[4:7]}-{digits_only[7:]}"
        else:
            # Return as-is for international or non-standard numbers
            return phone

    def _calculate_data_quality_score(self, record: Dict[str, Any]) -> float:
        """Calculate data quality score for the ActivityParty"""
        score = 0.0
        max_score = 100.0

        # Required fields scoring
        if record.get('activitypartyid'):
            score += 25  # Primary key exists

        if record.get('has_activity'):
            score += 25  # Activity reference exists

        if record.get('has_party'):
            score += 25  # Party reference exists

        # Participation type scoring
        if record.get('participation_type') != 'Unknown':
            score += 15  # Valid participation type

        # Address scoring
        if record.get('address_formatted'):
            score += 10  # Address/contact info exists

        # Timestamp scoring
        if record.get('createdon'):
            score += 5

        if record.get('modifiedon'):
            score += 5

        return min(score, max_score)

    def validate_record(self, record: Dict[str, Any]) -> bool:
        """Enhanced validation for ActivityParty records"""
        if not super().validate_record(record):
            return False

        # Check for required ActivityParty fields
        activity_id = record.get('_activityid_value')
        party_id = record.get('_partyid_value')

        if not activity_id:
            logger.warning(f"ActivityParty record {record.get('activitypartyid')} missing activity reference")
            return False

        if not party_id:
            logger.warning(f"ActivityParty record {record.get('activitypartyid')} missing party reference")
            return False

        return True

    def get_filter_query(self, mode: str = 'incremental') -> Optional[str]:
        """Get OData filter query for ActivityParty extraction"""

        if mode == 'incremental':
            # Get records modified in the last 24 hours
            return "Microsoft.Dynamics.CRM.LastXHours(PropertyName='modifiedon',PropertyValue=24)"
        elif mode == 'full':
            # No filter for full extraction
            return None
        else:
            # Default to incremental
            return "Microsoft.Dynamics.CRM.LastXHours(PropertyName='modifiedon',PropertyValue=24)"