"""
Opportunity Entity Extractor

This module handles extraction of Opportunity entities from D365 Dataverse.
Opportunities represent potential sales deals in the CRM system.
"""

from typing import Dict, Any, Optional
from loguru import logger
from decimal import Decimal

from .base import BaseExtractor
from .client import D365Client
from ..utils.file_manager import FileManager


class OpportunityExtractor(BaseExtractor):
    """Extractor for D365 Opportunity entities"""
    
    def __init__(self, client: Optional[D365Client] = None, config: Optional[Dict[str, Any]] = None, 
                 file_manager: Optional[FileManager] = None):
        """Initialize Opportunity extractor"""
        super().__init__(client, config, file_manager)
        logger.info("OpportunityExtractor initialized")
    
    def get_entity_name(self) -> str:
        """Return the D365 entity name"""
        return "opportunity"
    
    def apply_custom_transformations(
        self,
        transformed_record: Dict[str, Any],
        original_record: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Apply opportunity-specific transformations"""
        
        # Add opportunity-specific fields
        transformed_record['entity_category'] = 'Sales'
        
        # Create display name
        opp_name = transformed_record.get('name', '').strip() if transformed_record.get('name') else ''
        estimated_value = transformed_record.get('estimatedvalue')
        
        if opp_name:
            if estimated_value:
                try:
                    value_formatted = f"${float(estimated_value):,.2f}"
                    transformed_record['display_name'] = f"{opp_name} ({value_formatted})"
                except (ValueError, TypeError):
                    transformed_record['display_name'] = opp_name
            else:
                transformed_record['display_name'] = opp_name
        else:
            transformed_record['display_name'] = f"Opportunity {transformed_record.get('opportunityid', 'Unknown')}"
        
        # Handle estimated value formatting
        if estimated_value is not None:
            try:
                value_float = float(estimated_value)
                transformed_record['estimated_value_formatted'] = f"${value_float:,.2f}"
                
                # Categorize by deal size
                if value_float >= 100000:
                    transformed_record['deal_size_category'] = 'Enterprise'
                elif value_float >= 25000:
                    transformed_record['deal_size_category'] = 'Mid-Market'
                elif value_float >= 5000:
                    transformed_record['deal_size_category'] = 'Small Business'
                else:
                    transformed_record['deal_size_category'] = 'SMB'
            except (ValueError, TypeError):
                transformed_record['estimated_value_formatted'] = 'N/A'
                transformed_record['deal_size_category'] = 'Unknown'
        
        # Handle probability
        probability = transformed_record.get('probability')
        if probability is not None:
            try:
                prob_percent = float(probability)
                transformed_record['probability_formatted'] = f"{prob_percent:.1f}%"
                
                # Categorize by probability
                if prob_percent >= 80:
                    transformed_record['probability_category'] = 'High'
                elif prob_percent >= 50:
                    transformed_record['probability_category'] = 'Medium'
                elif prob_percent >= 25:
                    transformed_record['probability_category'] = 'Low'
                else:
                    transformed_record['probability_category'] = 'Very Low'
            except (ValueError, TypeError):
                transformed_record['probability_formatted'] = 'N/A'
                transformed_record['probability_category'] = 'Unknown'
        
        # Handle state code
        state_code = transformed_record.get('statecode')
        if state_code is not None:
            state_mapping = {
                0: 'Open',
                1: 'Won',
                2: 'Lost'
            }
            transformed_record['state_text'] = state_mapping.get(state_code, 'Unknown')
        
        # Handle status code  
        status_code = transformed_record.get('statuscode')
        if status_code is not None:
            status_mapping = {
                1: 'In Progress',
                2: 'On Hold', 
                3: 'Won',
                4: 'Canceled',
                5: 'Out-Sold'
            }
            transformed_record['status_text'] = status_mapping.get(status_code, 'Unknown')
        
        # Parse close date
        close_date = transformed_record.get('estimatedclosedate')
        if close_date:
            try:
                from datetime import datetime
                if isinstance(close_date, str):
                    # Parse ISO date string
                    if 'T' in close_date:
                        close_dt = datetime.fromisoformat(close_date.replace('Z', '+00:00'))
                    else:
                        close_dt = datetime.fromisoformat(close_date)
                    
                    transformed_record['estimated_close_month'] = close_dt.strftime('%Y-%m')
                    transformed_record['estimated_close_quarter'] = f"Q{((close_dt.month - 1) // 3) + 1} {close_dt.year}"
            except Exception as e:
                logger.debug(f"Could not parse close date {close_date}: {str(e)}")
        
        # Set record type
        transformed_record['record_type'] = 'Opportunity'
        
        # Set data quality indicators
        quality_score = self._calculate_data_quality_score(transformed_record)
        transformed_record['data_quality_score'] = quality_score
        
        return transformed_record
    
    def _calculate_data_quality_score(self, record: Dict[str, Any]) -> float:
        """Calculate data quality score for the opportunity"""
        score = 0.0
        max_score = 100.0
        
        # Required fields scoring
        if record.get('opportunityid'):
            score += 15  # Primary key exists
        
        if record.get('name'):
            score += 20  # Name exists
        
        if record.get('customerid'):
            score += 15  # Customer relationship exists
        
        # Financial information scoring
        if record.get('estimatedvalue') is not None:
            score += 20  # Estimated value exists
        
        if record.get('probability') is not None:
            score += 10  # Probability exists
        
        if record.get('estimatedclosedate'):
            score += 10  # Close date exists
        
        # Status information scoring
        if record.get('statecode') is not None:
            score += 5  # State is set
        
        if record.get('statuscode') is not None:
            score += 3  # Status is set
        
        # Timestamp scoring
        if record.get('createdon'):
            score += 1
        
        if record.get('modifiedon'):
            score += 1
        
        return min(score, max_score)
    
    def validate_record(self, record: Dict[str, Any]) -> bool:
        """Enhanced validation for Opportunity records"""
        # Call parent validation first
        if not super().validate_record(record):
            return False
        
        # Opportunity-specific validation
        opp_name = record.get('name', '').strip() if record.get('name') else ''
        if not opp_name:
            logger.warning(f"Opportunity {record.get('opportunityid')} has no name")
            return False
        
        # Check for suspicious data patterns
        if len(opp_name) < 3:
            logger.warning(f"Opportunity {record.get('opportunityid')} has very short name: {opp_name}")
            return False
        
        # Validate estimated value if present
        estimated_value = record.get('estimatedvalue')
        if estimated_value is not None:
            try:
                value_float = float(estimated_value)
                if value_float < 0:
                    logger.warning(f"Opportunity {record.get('opportunityid')} has negative estimated value: {value_float}")
                    return False
            except (ValueError, TypeError):
                logger.warning(f"Opportunity {record.get('opportunityid')} has invalid estimated value: {estimated_value}")
                return False
        
        return True
    
    async def get_opportunities_by_state(self, state_code: int) -> int:
        """Get count of opportunities by state code"""
        filter_query = f"statecode eq {state_code}"
        return await self.get_record_count(filter_query)
    
    async def get_opportunities_by_customer(self, customer_id: str) -> int:
        """Get count of opportunities for a specific customer"""
        filter_query = f"_customerid_value eq '{customer_id}'"
        return await self.get_record_count(filter_query)
    
    async def get_opportunities_created_after(self, date_threshold: str) -> int:
        """Get count of opportunities created after a specific date"""
        filter_query = f"createdon gt {date_threshold}"
        return await self.get_record_count(filter_query)
    
    async def get_opportunity_summary_stats(self) -> Dict[str, Any]:
        """Get summary statistics for opportunities"""
        logger.info("Gathering opportunity summary statistics...")
        
        try:
            # Get total count
            total_opportunities = await self.get_record_count()
            
            # Get counts for recent records (last 30 days)
            recent_threshold = "2024-12-01T00:00:00Z"  # Adjust as needed
            recent_opportunities = await self.get_opportunities_created_after(recent_threshold)
            
            # Get state breakdown
            open_opportunities = await self.get_opportunities_by_state(0)
            won_opportunities = await self.get_opportunities_by_state(1)
            lost_opportunities = await self.get_opportunities_by_state(2)
            
            return {
                'total_opportunities': total_opportunities,
                'recent_opportunities': recent_opportunities,
                'open_opportunities': open_opportunities,
                'won_opportunities': won_opportunities,
                'lost_opportunities': lost_opportunities,
                'entity_name': self.get_entity_name(),
                'extraction_timestamp': self.get_current_timestamp()
            }
            
        except Exception as e:
            logger.error(f"Failed to get opportunity summary stats: {str(e)}")
            return {
                'error': str(e),
                'entity_name': self.get_entity_name()
            }
    
    def get_current_timestamp(self) -> str:
        """Get current timestamp in ISO format"""
        from datetime import datetime
        return datetime.utcnow().isoformat() + 'Z'