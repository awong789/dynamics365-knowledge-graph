"""
Account Entity Extractor

This module handles extraction of Account entities from D365 Dataverse.
Accounts represent companies and organizations in the CRM system.
"""

from typing import Dict, Any, Optional
from loguru import logger

from .base import BaseExtractor
from .client import D365Client
from ..utils.file_manager import FileManager


class AccountExtractor(BaseExtractor):
    """Extractor for D365 Account entities"""
    
    def __init__(self, client: Optional[D365Client] = None, config: Optional[Dict[str, Any]] = None, 
                 file_manager: Optional[FileManager] = None):
        """Initialize Account extractor"""
        super().__init__(client, config, file_manager)
        logger.info("AccountExtractor initialized")
    
    def get_entity_name(self) -> str:
        """Return the D365 entity name"""
        return "account"
    
    def apply_custom_transformations(
        self,
        transformed_record: Dict[str, Any],
        original_record: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Apply account-specific transformations"""
        
        # Add account-specific fields
        transformed_record['entity_category'] = 'Organization'
        
        # Standardize phone number format
        if 'telephone1' in transformed_record and transformed_record['telephone1']:
            transformed_record['primary_phone'] = self._format_phone_number(
                transformed_record['telephone1']
            )
        
        # Create display name
        account_name = transformed_record.get('name', '')
        account_number = transformed_record.get('accountnumber', '')
        
        if account_name and account_number:
            transformed_record['display_name'] = f"{account_name} ({account_number})"
        elif account_name:
            transformed_record['display_name'] = account_name
        else:
            transformed_record['display_name'] = f"Account {transformed_record.get('accountid', 'Unknown')}"
        
        # Parse address information
        if 'address1_city' in transformed_record or 'address1_country' in transformed_record:
            address_parts = []

            city = transformed_record.get('address1_city')
            country = transformed_record.get('address1_country')

            if city:
                city = str(city).strip()
                if city:
                    address_parts.append(city)
            if country:
                country = str(country).strip()
                if country:
                    address_parts.append(country)

            if address_parts:
                transformed_record['location_summary'] = ', '.join(address_parts)
        
        # Add business classification
        transformed_record['record_type'] = 'Business'
        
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
        """Calculate data quality score for the account"""
        score = 0.0
        max_score = 100.0
        
        # Required fields scoring
        if record.get('accountid'):
            score += 20  # Primary key exists
        
        if record.get('name'):
            score += 25  # Name exists
        
        if record.get('accountnumber'):
            score += 15  # Account number exists
        
        # Contact information scoring
        if record.get('emailaddress1'):
            score += 15  # Email exists
        
        if record.get('telephone1'):
            score += 10  # Phone exists
        
        # Address information scoring
        if record.get('address1_city'):
            score += 5
        
        if record.get('address1_country'):
            score += 5
        
        # Timestamp scoring
        if record.get('createdon'):
            score += 3
        
        if record.get('modifiedon'):
            score += 2
        
        return min(score, max_score)
    
    def validate_record(self, record: Dict[str, Any]) -> bool:
        """Enhanced validation for Account records"""
        # Call parent validation first
        if not super().validate_record(record):
            return False

        # Account-specific validation
        account_name = record.get('name')
        if not account_name:
            logger.warning(f"Account {record.get('accountid')} has no name")
            return False

        account_name = str(account_name).strip()
        if not account_name:
            logger.warning(f"Account {record.get('accountid')} has empty name")
            return False

        # Check for suspicious data patterns
        if len(account_name) < 2:
            logger.warning(f"Account {record.get('accountid')} has very short name: {account_name}")
            return False

        return True
    
    async def get_accounts_by_city(self, city: str) -> int:
        """Get count of accounts in a specific city"""
        filter_query = f"address1_city eq '{city}'"
        return await self.get_record_count(filter_query)
    
    async def get_accounts_created_after(self, date_threshold: str) -> int:
        """Get count of accounts created after a specific date"""
        filter_query = f"createdon gt {date_threshold}"
        return await self.get_record_count(filter_query)
    
    async def get_account_summary_stats(self) -> Dict[str, Any]:
        """Get summary statistics for accounts"""
        logger.info("Gathering account summary statistics...")
        
        try:
            # Get total count
            total_accounts = await self.get_record_count()
            
            # Get counts for recent records (last 30 days)
            recent_threshold = "2024-12-01T00:00:00Z"  # Adjust as needed
            recent_accounts = await self.get_accounts_created_after(recent_threshold)
            
            return {
                'total_accounts': total_accounts,
                'recent_accounts': recent_accounts,
                'entity_name': self.get_entity_name(),
                'extraction_timestamp': self.get_current_timestamp()
            }
            
        except Exception as e:
            logger.error(f"Failed to get account summary stats: {str(e)}")
            return {
                'error': str(e),
                'entity_name': self.get_entity_name()
            }
    
    def get_current_timestamp(self) -> str:
        """Get current timestamp in ISO format"""
        from datetime import datetime
        return datetime.utcnow().isoformat() + 'Z'