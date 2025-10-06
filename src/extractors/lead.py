"""
Lead Entity Extractor

This module handles extraction of Lead entities from D365 Dataverse.
Leads represent potential customers/sales prospects in the CRM system.
"""

from typing import Dict, Any, Optional
from loguru import logger

from .base import BaseExtractor
from .client import D365Client
from ..utils.file_manager import FileManager


class LeadExtractor(BaseExtractor):
    """Extractor for D365 Lead entities"""
    
    def __init__(self, client: Optional[D365Client] = None, config: Optional[Dict[str, Any]] = None, 
                 file_manager: Optional[FileManager] = None):
        """Initialize Lead extractor"""
        super().__init__(client, config, file_manager)
        logger.info("LeadExtractor initialized")
    
    def get_entity_name(self) -> str:
        """Return the D365 entity name"""
        return "lead"
    
    def apply_custom_transformations(
        self,
        transformed_record: Dict[str, Any],
        original_record: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Apply lead-specific transformations"""
        
        # Add lead-specific fields
        transformed_record['entity_category'] = 'Prospect'
        
        # Standardize phone number format
        if 'telephone1' in transformed_record and transformed_record['telephone1']:
            transformed_record['primary_phone'] = self._format_phone_number(
                transformed_record['telephone1']
            )
        
        # Create display name
        full_name = transformed_record.get('fullname', '').strip() if transformed_record.get('fullname') else ''
        company_name = transformed_record.get('companyname', '').strip() if transformed_record.get('companyname') else ''
        
        if full_name and company_name:
            transformed_record['display_name'] = f"{full_name} - {company_name}"
        elif full_name:
            transformed_record['display_name'] = full_name
        elif company_name:
            transformed_record['display_name'] = company_name
        else:
            transformed_record['display_name'] = f"Lead {transformed_record.get('leadid', 'Unknown')}"
        
        # Handle lead quality code
        lead_quality = transformed_record.get('leadqualitycode')
        if lead_quality is not None:
            quality_mapping = {
                1: 'Hot',
                2: 'Warm', 
                3: 'Cold',
                4: 'Qualified'
            }
            transformed_record['lead_quality_text'] = quality_mapping.get(lead_quality, 'Unknown')
        
        # Handle lead status
        lead_status = transformed_record.get('leadstatus')
        if lead_status is not None:
            status_mapping = {
                1: 'New',
                2: 'Contacted',
                3: 'Qualified',
                4: 'Lost',
                5: 'Cannot Contact',
                6: 'No Longer Interested',
                7: 'Canceled'
            }
            transformed_record['lead_status_text'] = status_mapping.get(lead_status, 'Unknown')
        
        # Set record type
        transformed_record['record_type'] = 'Lead'
        
        # Business classification
        if company_name:
            transformed_record['business_type'] = 'Business'
        else:
            transformed_record['business_type'] = 'Individual'
        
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
        """Calculate data quality score for the lead"""
        score = 0.0
        max_score = 100.0
        
        # Required fields scoring
        if record.get('leadid'):
            score += 20  # Primary key exists
        
        if record.get('fullname'):
            score += 20  # Name exists
        
        if record.get('companyname'):
            score += 15  # Company exists
        
        # Contact information scoring
        if record.get('emailaddress1'):
            score += 20  # Email exists (crucial for leads)
        
        if record.get('telephone1'):
            score += 10  # Phone exists
        
        # Lead qualification scoring  
        if record.get('leadqualitycode'):
            score += 10  # Lead quality is set
        
        if record.get('leadstatus'):
            score += 5  # Lead status is set
        
        # Timestamp scoring
        if record.get('createdon'):
            score += 3
        
        if record.get('modifiedon'):
            score += 2
        
        return min(score, max_score)
    
    def validate_record(self, record: Dict[str, Any]) -> bool:
        """Enhanced validation for Lead records"""
        # Call parent validation first
        if not super().validate_record(record):
            return False
        
        # Lead-specific validation
        full_name = record.get('fullname', '').strip() if record.get('fullname') else ''
        company_name = record.get('companyname', '').strip() if record.get('companyname') else ''
        
        # Must have either a name or company name
        if not full_name and not company_name:
            logger.warning(f"Lead {record.get('leadid')} has neither full name nor company name")
            return False
        
        # Check for suspicious data patterns
        if full_name and len(full_name) < 2:
            logger.warning(f"Lead {record.get('leadid')} has very short full name: {full_name}")
            return False
        
        return True
    
    async def get_leads_by_quality(self, quality_code: int) -> int:
        """Get count of leads by quality code"""
        filter_query = f"leadqualitycode eq {quality_code}"
        return await self.get_record_count(filter_query)
    
    async def get_leads_by_status(self, status_code: int) -> int:
        """Get count of leads by status code"""
        filter_query = f"leadstatus eq {status_code}"
        return await self.get_record_count(filter_query)
    
    async def get_leads_created_after(self, date_threshold: str) -> int:
        """Get count of leads created after a specific date"""
        filter_query = f"createdon gt {date_threshold}"
        return await self.get_record_count(filter_query)
    
    async def get_lead_summary_stats(self) -> Dict[str, Any]:
        """Get summary statistics for leads"""
        logger.info("Gathering lead summary statistics...")
        
        try:
            # Get total count
            total_leads = await self.get_record_count()
            
            # Get counts for recent records (last 30 days)
            recent_threshold = "2024-12-01T00:00:00Z"  # Adjust as needed
            recent_leads = await self.get_leads_created_after(recent_threshold)
            
            # Get quality breakdown
            hot_leads = await self.get_leads_by_quality(1)
            warm_leads = await self.get_leads_by_quality(2)
            cold_leads = await self.get_leads_by_quality(3)
            
            return {
                'total_leads': total_leads,
                'recent_leads': recent_leads,
                'hot_leads': hot_leads,
                'warm_leads': warm_leads,
                'cold_leads': cold_leads,
                'entity_name': self.get_entity_name(),
                'extraction_timestamp': self.get_current_timestamp()
            }
            
        except Exception as e:
            logger.error(f"Failed to get lead summary stats: {str(e)}")
            return {
                'error': str(e),
                'entity_name': self.get_entity_name()
            }
    
    def get_current_timestamp(self) -> str:
        """Get current timestamp in ISO format"""
        from datetime import datetime
        return datetime.utcnow().isoformat() + 'Z'