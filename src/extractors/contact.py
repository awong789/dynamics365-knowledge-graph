"""
Contact Entity Extractor

This module handles extraction of Contact entities from D365 Dataverse.
Contacts represent individuals/persons in the CRM system.
"""

from typing import Dict, Any, Optional
from loguru import logger

from .base import BaseExtractor
from .client import D365Client
from ..utils.file_manager import FileManager


class ContactExtractor(BaseExtractor):
    """Extractor for D365 Contact entities"""
    
    def __init__(self, client: Optional[D365Client] = None, config: Optional[Dict[str, Any]] = None, 
                 file_manager: Optional[FileManager] = None):
        """Initialize Contact extractor"""
        super().__init__(client, config, file_manager)
        logger.info("ContactExtractor initialized")
    
    def get_entity_name(self) -> str:
        """Return the D365 entity name"""
        return "contact"
    
    def apply_custom_transformations(
        self,
        transformed_record: Dict[str, Any],
        original_record: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Apply contact-specific transformations"""
        
        # Add contact-specific fields
        transformed_record['entity_category'] = 'Person'
        
        # Standardize phone number format
        if 'telephone1' in transformed_record and transformed_record['telephone1']:
            transformed_record['primary_phone'] = self._format_phone_number(
                transformed_record['telephone1']
            )
        
        # Create display name from name parts
        first_name = transformed_record.get('firstname', '').strip() if transformed_record.get('firstname') else ''
        last_name = transformed_record.get('lastname', '').strip() if transformed_record.get('lastname') else ''
        full_name = transformed_record.get('fullname', '').strip() if transformed_record.get('fullname') else ''
        
        if full_name:
            transformed_record['display_name'] = full_name
        elif first_name and last_name:
            transformed_record['display_name'] = f"{first_name} {last_name}"
        elif first_name:
            transformed_record['display_name'] = first_name
        elif last_name:
            transformed_record['display_name'] = last_name
        else:
            transformed_record['display_name'] = f"Contact {transformed_record.get('contactid', 'Unknown')}"
        
        # Parse name components if fullname exists but first/last don't
        if full_name and not first_name and not last_name:
            name_parts = full_name.split(' ', 1)
            if len(name_parts) >= 2:
                transformed_record['first_name_derived'] = name_parts[0]
                transformed_record['last_name_derived'] = name_parts[1]
            elif len(name_parts) == 1:
                transformed_record['first_name_derived'] = name_parts[0]
        
        # Set record type
        transformed_record['record_type'] = 'Person'
        
        # Handle parent customer relationship
        if '_parentcustomerid_value' in transformed_record and transformed_record['_parentcustomerid_value']:
            transformed_record['has_parent_account'] = True
        else:
            transformed_record['has_parent_account'] = False
        
        # Set data quality indicators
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
            # Return original if doesn't match standard patterns
            return phone
    
    def _calculate_data_quality_score(self, record: Dict[str, Any]) -> float:
        """Calculate data quality score for the contact"""
        score = 0.0
        max_score = 100.0
        
        # Required fields scoring
        if record.get('contactid'):
            score += 20  # Primary key exists
        
        if record.get('fullname') or (record.get('firstname') and record.get('lastname')):
            score += 25  # Name exists
        
        # Contact information scoring
        if record.get('emailaddress1'):
            score += 20  # Email exists (more important for contacts)
        
        if record.get('telephone1'):
            score += 15  # Phone exists
        
        # Business relationship scoring
        if record.get('_parentcustomerid_value'):
            score += 10  # Has parent account relationship
        
        # Name completeness scoring
        if record.get('firstname') and record.get('lastname'):
            score += 5  # Both first and last name
        
        # Timestamp scoring
        if record.get('createdon'):
            score += 3
        
        if record.get('modifiedon'):
            score += 2
        
        return min(score, max_score)
    
    def validate_record(self, record: Dict[str, Any]) -> bool:
        """Enhanced validation for Contact records"""
        # Call parent validation first
        if not super().validate_record(record):
            return False
        
        # Contact-specific validation
        full_name = record.get('fullname', '').strip() if record.get('fullname') else ''
        first_name = record.get('firstname', '').strip() if record.get('firstname') else ''
        last_name = record.get('lastname', '').strip() if record.get('lastname') else ''
        
        # Must have some form of name
        if not full_name and not first_name and not last_name:
            logger.warning(f"Contact {record.get('contactid')} has no name fields")
            return False
        
        # Check for suspicious data patterns
        if full_name and len(full_name) < 2:
            logger.warning(f"Contact {record.get('contactid')} has very short full name: {full_name}")
            return False
        
        return True
    
    async def get_contacts_by_account(self, account_id: str) -> int:
        """Get count of contacts for a specific account"""
        filter_query = f"_parentcustomerid_value eq '{account_id}'"
        return await self.get_record_count(filter_query)
    
    async def get_contacts_created_after(self, date_threshold: str) -> int:
        """Get count of contacts created after a specific date"""
        filter_query = f"createdon gt {date_threshold}"
        return await self.get_record_count(filter_query)
    
    async def get_contact_summary_stats(self) -> Dict[str, Any]:
        """Get summary statistics for contacts"""
        logger.info("Gathering contact summary statistics...")
        
        try:
            # Get total count
            total_contacts = await self.get_record_count()
            
            # Get counts for recent records (last 30 days)
            recent_threshold = "2024-12-01T00:00:00Z"  # Adjust as needed
            recent_contacts = await self.get_contacts_created_after(recent_threshold)
            
            return {
                'total_contacts': total_contacts,
                'recent_contacts': recent_contacts,
                'entity_name': self.get_entity_name(),
                'extraction_timestamp': self.get_current_timestamp()
            }
            
        except Exception as e:
            logger.error(f"Failed to get contact summary stats: {str(e)}")
            return {
                'error': str(e),
                'entity_name': self.get_entity_name()
            }
    
    def get_current_timestamp(self) -> str:
        """Get current timestamp in ISO format"""
        from datetime import datetime
        return datetime.utcnow().isoformat() + 'Z'