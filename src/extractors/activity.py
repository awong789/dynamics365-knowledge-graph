"""
Activity Entity Extractors

This module handles extraction of Activity entities from D365 Dataverse.
Activities include Email, PhoneCall, and Appointment entities that represent
customer interactions and communications.
"""

from typing import Dict, Any, Optional
from loguru import logger

from .base import BaseExtractor
from .client import D365Client
from ..utils.file_manager import FileManager


class EmailExtractor(BaseExtractor):
    """Extractor for D365 Email entities"""
    
    def __init__(self, client: Optional[D365Client] = None, config: Optional[Dict[str, Any]] = None, 
                 file_manager: Optional[FileManager] = None):
        """Initialize Email extractor"""
        super().__init__(client, config, file_manager)
        logger.info("EmailExtractor initialized")
    
    def get_entity_name(self) -> str:
        """Return the D365 entity name"""
        return "email"
    
    def apply_custom_transformations(
        self,
        transformed_record: Dict[str, Any],
        original_record: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Apply email-specific transformations"""
        
        transformed_record['entity_category'] = 'Activity'
        transformed_record['activity_type'] = 'Email'
        
        # Create display name
        subject = transformed_record.get('subject', '').strip() if transformed_record.get('subject') else ''
        if subject:
            # Truncate long subjects
            if len(subject) > 50:
                transformed_record['display_name'] = f"{subject[:47]}..."
            else:
                transformed_record['display_name'] = subject
        else:
            transformed_record['display_name'] = f"Email {transformed_record.get('activityid', 'Unknown')}"
        
        # Handle state code for activities
        state_code = transformed_record.get('statecode')
        if state_code is not None:
            state_mapping = {
                0: 'Open',
                1: 'Completed',
                2: 'Canceled',
                3: 'Scheduled'
            }
            transformed_record['state_text'] = state_mapping.get(state_code, 'Unknown')
        
        # Handle regarding relationship with expanded data
        regarding_data = transformed_record.get('regardingobjectid')
        if regarding_data and isinstance(regarding_data, dict):
            # Extract expanded regarding object information
            transformed_record['has_regarding'] = True
            transformed_record['regarding_entity_type'] = regarding_data.get('@odata.type', '').replace('Microsoft.Dynamics.CRM.', '') if regarding_data.get('@odata.type') else 'Unknown'
            transformed_record['regarding_name'] = regarding_data.get('name') or regarding_data.get('fullname') or regarding_data.get('subject', 'Unknown')
            transformed_record['regarding_id'] = regarding_data.get('id') or regarding_data.get('accountid') or regarding_data.get('contactid') or regarding_data.get('leadid')
        elif transformed_record.get('regardingobjectid'):
            # Simple GUID reference without expansion
            transformed_record['has_regarding'] = True
            transformed_record['regarding_entity_type'] = 'Unknown'
            transformed_record['regarding_id'] = transformed_record['regardingobjectid']
        else:
            transformed_record['has_regarding'] = False

        # Note: from/to information will be available via ActivityParty extraction
        # For now, mark as requiring ActivityParty lookup
        transformed_record['requires_activityparty_lookup'] = True
        
        transformed_record['record_type'] = 'Email'
        
        quality_score = self._calculate_data_quality_score(transformed_record)
        transformed_record['data_quality_score'] = quality_score
        
        return transformed_record
    
    def _calculate_data_quality_score(self, record: Dict[str, Any]) -> float:
        """Calculate data quality score for the email"""
        score = 0.0
        max_score = 100.0
        
        # Required fields scoring
        if record.get('activityid'):
            score += 20  # Primary key exists
        
        if record.get('subject'):
            score += 25  # Subject exists
        
        # Communication fields scoring (now handled via ActivityParty)
        if record.get('requires_activityparty_lookup'):
            score += 10  # Will get sender/recipient via ActivityParty

        if record.get('has_regarding'):
            score += 20  # Has regarding relationship

        if record.get('description'):
            score += 10  # Body/description exists
        
        # Timestamp scoring
        if record.get('actualstart'):
            score += 3  # Activity start time
        
        if record.get('createdon'):
            score += 1
        
        if record.get('modifiedon'):
            score += 1
        
        return min(score, max_score)
    
    def validate_record(self, record: Dict[str, Any]) -> bool:
        """Enhanced validation for Email records"""
        if not super().validate_record(record):
            return False
        
        # Email-specific validation
        subject = record.get('subject', '').strip() if record.get('subject') else ''
        if not subject:
            logger.warning(f"Email {record.get('activityid')} has no subject")
            # Don't fail validation - emails can have empty subjects
        
        return True


class PhoneCallExtractor(BaseExtractor):
    """Extractor for D365 PhoneCall entities"""
    
    def __init__(self, client: Optional[D365Client] = None, config: Optional[Dict[str, Any]] = None, 
                 file_manager: Optional[FileManager] = None):
        """Initialize PhoneCall extractor"""
        super().__init__(client, config, file_manager)
        logger.info("PhoneCallExtractor initialized")
    
    def get_entity_name(self) -> str:
        """Return the D365 entity name"""
        return "phonecall"
    
    def apply_custom_transformations(
        self,
        transformed_record: Dict[str, Any],
        original_record: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Apply phone call-specific transformations"""
        
        transformed_record['entity_category'] = 'Activity'
        transformed_record['activity_type'] = 'Phone Call'
        
        # Create display name
        subject = transformed_record.get('subject', '').strip() if transformed_record.get('subject') else ''
        phone_number = transformed_record.get('phonenumber', '').strip() if transformed_record.get('phonenumber') else ''
        
        if subject:
            transformed_record['display_name'] = subject
        elif phone_number:
            transformed_record['display_name'] = f"Call to {phone_number}"
        else:
            transformed_record['display_name'] = f"Phone Call {transformed_record.get('activityid', 'Unknown')}"
        
        # Handle duration
        duration = transformed_record.get('actualdurationminutes')
        if duration is not None:
            try:
                duration_int = int(duration)
                if duration_int >= 60:
                    hours = duration_int // 60
                    minutes = duration_int % 60
                    transformed_record['duration_formatted'] = f"{hours}h {minutes}m"
                else:
                    transformed_record['duration_formatted'] = f"{duration_int}m"
            except (ValueError, TypeError):
                transformed_record['duration_formatted'] = 'Unknown'
        
        # Format phone number
        if phone_number:
            transformed_record['formatted_phone'] = self._format_phone_number(phone_number)
        
        # Handle state code
        state_code = transformed_record.get('statecode')
        if state_code is not None:
            state_mapping = {
                0: 'Open',
                1: 'Completed',
                2: 'Canceled',
                3: 'Scheduled'
            }
            transformed_record['state_text'] = state_mapping.get(state_code, 'Unknown')

        # Handle regarding relationship with expanded data
        regarding_data = transformed_record.get('regardingobjectid')
        if regarding_data and isinstance(regarding_data, dict):
            # Extract expanded regarding object information
            transformed_record['has_regarding'] = True
            transformed_record['regarding_entity_type'] = regarding_data.get('@odata.type', '').replace('Microsoft.Dynamics.CRM.', '') if regarding_data.get('@odata.type') else 'Unknown'
            transformed_record['regarding_name'] = regarding_data.get('name') or regarding_data.get('fullname') or regarding_data.get('subject', 'Unknown')
            transformed_record['regarding_id'] = regarding_data.get('id') or regarding_data.get('accountid') or regarding_data.get('contactid') or regarding_data.get('leadid')
        elif transformed_record.get('regardingobjectid'):
            # Simple GUID reference without expansion
            transformed_record['has_regarding'] = True
            transformed_record['regarding_entity_type'] = 'Unknown'
            transformed_record['regarding_id'] = transformed_record['regardingobjectid']
        else:
            transformed_record['has_regarding'] = False

        # Note: from/to information will be available via ActivityParty extraction
        transformed_record['requires_activityparty_lookup'] = True

        transformed_record['record_type'] = 'Phone Call'
        
        quality_score = self._calculate_data_quality_score(transformed_record)
        transformed_record['data_quality_score'] = quality_score
        
        return transformed_record
    
    def _format_phone_number(self, phone: str) -> str:
        """Format phone number to standard format"""
        if not phone:
            return ""
        
        # Remove all non-numeric characters
        digits_only = ''.join(filter(str.isdigit, phone))
        
        # Basic formatting for US numbers
        if len(digits_only) == 10:
            return f"({digits_only[:3]}) {digits_only[3:6]}-{digits_only[6:]}"
        elif len(digits_only) == 11 and digits_only[0] == '1':
            return f"+1 ({digits_only[1:4]}) {digits_only[4:7]}-{digits_only[7:]}"
        else:
            return phone
    
    def _calculate_data_quality_score(self, record: Dict[str, Any]) -> float:
        """Calculate data quality score for the phone call"""
        score = 0.0
        max_score = 100.0
        
        # Required fields scoring
        if record.get('activityid'):
            score += 20  # Primary key exists
        
        if record.get('subject'):
            score += 20  # Subject exists
        
        # Communication fields scoring
        if record.get('phonenumber'):
            score += 25  # Phone number exists
        
        if record.get('description'):
            score += 10  # Description exists
        
        if record.get('actualdurationminutes'):
            score += 10  # Duration recorded
        
        # Relationship scoring
        if record.get('regardingobjectid'):
            score += 10  # Related to another record
        
        # Timestamp scoring
        if record.get('actualstart'):
            score += 3  # Activity start time
        
        if record.get('createdon'):
            score += 1
        
        if record.get('modifiedon'):
            score += 1
        
        return min(score, max_score)
    
    def validate_record(self, record: Dict[str, Any]) -> bool:
        """Enhanced validation for PhoneCall records"""
        if not super().validate_record(record):
            return False
        
        # Phone call validation is less strict
        return True


class AppointmentExtractor(BaseExtractor):
    """Extractor for D365 Appointment entities"""
    
    def __init__(self, client: Optional[D365Client] = None, config: Optional[Dict[str, Any]] = None, 
                 file_manager: Optional[FileManager] = None):
        """Initialize Appointment extractor"""
        super().__init__(client, config, file_manager)
        logger.info("AppointmentExtractor initialized")
    
    def get_entity_name(self) -> str:
        """Return the D365 entity name"""
        return "appointment"
    
    def apply_custom_transformations(
        self,
        transformed_record: Dict[str, Any],
        original_record: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Apply appointment-specific transformations"""
        
        transformed_record['entity_category'] = 'Activity'
        transformed_record['activity_type'] = 'Appointment'
        
        # Create display name
        subject = transformed_record.get('subject', '').strip() if transformed_record.get('subject') else ''
        location = transformed_record.get('location', '').strip() if transformed_record.get('location') else ''
        
        if subject and location:
            transformed_record['display_name'] = f"{subject} @ {location}"
        elif subject:
            transformed_record['display_name'] = subject
        elif location:
            transformed_record['display_name'] = f"Meeting @ {location}"
        else:
            transformed_record['display_name'] = f"Appointment {transformed_record.get('activityid', 'Unknown')}"
        
        # Handle scheduled vs actual times
        scheduled_start = transformed_record.get('scheduledstart')
        scheduled_end = transformed_record.get('scheduledend')
        actual_start = transformed_record.get('actualstart')
        actual_end = transformed_record.get('actualend')
        
        if scheduled_start and scheduled_end:
            transformed_record['has_schedule'] = True
        
        if actual_start and actual_end:
            transformed_record['has_actuals'] = True
            transformed_record['appointment_completed'] = True
        else:
            transformed_record['appointment_completed'] = False
        
        # Handle state code
        state_code = transformed_record.get('statecode')
        if state_code is not None:
            state_mapping = {
                0: 'Open',
                1: 'Completed',
                2: 'Canceled',
                3: 'Scheduled'
            }
            transformed_record['state_text'] = state_mapping.get(state_code, 'Unknown')

        # Handle regarding relationship with expanded data
        regarding_data = transformed_record.get('regardingobjectid')
        if regarding_data and isinstance(regarding_data, dict):
            # Extract expanded regarding object information
            transformed_record['has_regarding'] = True
            transformed_record['regarding_entity_type'] = regarding_data.get('@odata.type', '').replace('Microsoft.Dynamics.CRM.', '') if regarding_data.get('@odata.type') else 'Unknown'
            transformed_record['regarding_name'] = regarding_data.get('name') or regarding_data.get('fullname') or regarding_data.get('subject', 'Unknown')
            transformed_record['regarding_id'] = regarding_data.get('id') or regarding_data.get('accountid') or regarding_data.get('contactid') or regarding_data.get('leadid')
        elif transformed_record.get('regardingobjectid'):
            # Simple GUID reference without expansion
            transformed_record['has_regarding'] = True
            transformed_record['regarding_entity_type'] = 'Unknown'
            transformed_record['regarding_id'] = transformed_record['regardingobjectid']
        else:
            transformed_record['has_regarding'] = False

        # Note: from/to information will be available via ActivityParty extraction
        transformed_record['requires_activityparty_lookup'] = True

        transformed_record['record_type'] = 'Appointment'
        
        quality_score = self._calculate_data_quality_score(transformed_record)
        transformed_record['data_quality_score'] = quality_score
        
        return transformed_record
    
    def _calculate_data_quality_score(self, record: Dict[str, Any]) -> float:
        """Calculate data quality score for the appointment"""
        score = 0.0
        max_score = 100.0
        
        # Required fields scoring
        if record.get('activityid'):
            score += 20  # Primary key exists
        
        if record.get('subject'):
            score += 25  # Subject exists
        
        # Schedule fields scoring
        if record.get('scheduledstart'):
            score += 15  # Scheduled start time
        
        if record.get('scheduledend'):
            score += 10  # Scheduled end time
        
        if record.get('location'):
            score += 10  # Location specified
        
        # Completion fields scoring
        if record.get('actualstart'):
            score += 5  # Actual start recorded
        
        if record.get('actualend'):
            score += 5  # Actual end recorded
        
        # Relationship scoring
        if record.get('regardingobjectid'):
            score += 5  # Related to another record
        
        # Description scoring
        if record.get('description'):
            score += 3  # Description exists
        
        # Timestamp scoring
        if record.get('createdon'):
            score += 1
        
        if record.get('modifiedon'):
            score += 1
        
        return min(score, max_score)
    
    def validate_record(self, record: Dict[str, Any]) -> bool:
        """Enhanced validation for Appointment records"""
        if not super().validate_record(record):
            return False
        
        # Appointment validation is flexible
        return True
    
    # Common utility method for all activity extractors
    def get_current_timestamp(self) -> str:
        """Get current timestamp in ISO format"""
        from datetime import datetime
        return datetime.utcnow().isoformat() + 'Z'


# Add the method to all activity extractors
EmailExtractor.get_current_timestamp = AppointmentExtractor.get_current_timestamp
PhoneCallExtractor.get_current_timestamp = AppointmentExtractor.get_current_timestamp