"""
Note Entity Extractor

This module handles extraction of Note (Annotation) entities from D365 Dataverse.
Notes represent annotations and attachments in the CRM system.
"""

from typing import Dict, Any, Optional
from loguru import logger

from .base import BaseExtractor
from .client import D365Client
from ..utils.file_manager import FileManager


class NoteExtractor(BaseExtractor):
    """Extractor for D365 Annotation (Note) entities"""
    
    def __init__(self, client: Optional[D365Client] = None, config: Optional[Dict[str, Any]] = None, 
                 file_manager: Optional[FileManager] = None):
        """Initialize Note extractor"""
        super().__init__(client, config, file_manager)
        logger.info("NoteExtractor initialized")
    
    def get_entity_name(self) -> str:
        """Return the D365 entity name"""
        return "annotation"
    
    def apply_custom_transformations(
        self,
        transformed_record: Dict[str, Any],
        original_record: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Apply note-specific transformations"""
        
        transformed_record['entity_category'] = 'Content'
        transformed_record['record_type'] = 'Note'
        
        # Create display name
        subject = transformed_record.get('subject', '').strip() if transformed_record.get('subject') else ''
        note_text = transformed_record.get('notetext', '').strip() if transformed_record.get('notetext') else ''
        
        if subject:
            # Truncate long subjects
            if len(subject) > 50:
                transformed_record['display_name'] = f"{subject[:47]}..."
            else:
                transformed_record['display_name'] = subject
        elif note_text:
            # Use first part of note text if no subject
            if len(note_text) > 50:
                transformed_record['display_name'] = f"{note_text[:47]}..."
            else:
                transformed_record['display_name'] = note_text
        else:
            transformed_record['display_name'] = f"Note {transformed_record.get('annotationid', 'Unknown')}"
        
        # Analyze note content
        if note_text:
            text_length = len(note_text)
            transformed_record['note_length'] = text_length
            
            # Categorize by length
            if text_length > 1000:
                transformed_record['note_size_category'] = 'Long'
            elif text_length > 200:
                transformed_record['note_size_category'] = 'Medium'
            elif text_length > 50:
                transformed_record['note_size_category'] = 'Short'
            else:
                transformed_record['note_size_category'] = 'Brief'
            
            # Count words (approximate)
            word_count = len(note_text.split())
            transformed_record['approximate_word_count'] = word_count
        else:
            transformed_record['note_length'] = 0
            transformed_record['note_size_category'] = 'Empty'
            transformed_record['approximate_word_count'] = 0
        
        # Handle object relationship
        object_id = transformed_record.get('objectid')
        object_type_code = transformed_record.get('objecttypecode')
        
        if object_id and object_type_code:
            transformed_record['has_parent_object'] = True
            
            # Map common object type codes to entity names
            type_mapping = {
                1: 'Account',
                2: 'Contact', 
                3: 'Opportunity',
                4: 'Lead',
                1084: 'Order',
                1090: 'Invoice'
            }
            
            entity_type = type_mapping.get(object_type_code, f'Entity_{object_type_code}')
            transformed_record['parent_entity_type'] = entity_type
        else:
            transformed_record['has_parent_object'] = False
        
        # Check if this is likely an attachment vs text note
        # In D365, attachments are stored as annotations with additional fields
        has_text = bool(note_text and note_text.strip())
        has_subject = bool(subject and subject.strip())
        
        if has_text or has_subject:
            transformed_record['content_type'] = 'Text Note'
        else:
            transformed_record['content_type'] = 'Attachment'  # Likely attachment without text
        
        quality_score = self._calculate_data_quality_score(transformed_record)
        transformed_record['data_quality_score'] = quality_score
        
        return transformed_record
    
    def _calculate_data_quality_score(self, record: Dict[str, Any]) -> float:
        """Calculate data quality score for the note"""
        score = 0.0
        max_score = 100.0
        
        # Required fields scoring
        if record.get('annotationid'):
            score += 20  # Primary key exists
        
        # Content scoring
        if record.get('subject'):
            score += 25  # Subject exists
        
        if record.get('notetext'):
            score += 25  # Note text exists
            
            # Bonus for substantial content
            note_length = len(record.get('notetext', ''))
            if note_length > 100:
                score += 10  # Substantial content
        
        # Relationship scoring
        if record.get('objectid'):
            score += 15  # Related to another record
        
        if record.get('objecttypecode'):
            score += 5  # Object type specified
        
        # Timestamp scoring
        if record.get('createdon'):
            score += 5
        
        if record.get('modifiedon'):
            score += 5
        
        return min(score, max_score)
    
    def validate_record(self, record: Dict[str, Any]) -> bool:
        """Enhanced validation for Note records"""
        if not super().validate_record(record):
            return False
        
        # Note-specific validation
        subject = record.get('subject', '').strip() if record.get('subject') else ''
        note_text = record.get('notetext', '').strip() if record.get('notetext') else ''
        
        # At least one of subject or note text should exist
        if not subject and not note_text:
            logger.warning(f"Note {record.get('annotationid')} has neither subject nor note text")
            # Don't fail validation - empty notes can exist as placeholders
        
        return True
    
    async def get_notes_by_entity_type(self, entity_type_code: int) -> int:
        """Get count of notes for a specific entity type"""
        filter_query = f"objecttypecode eq {entity_type_code}"
        return await self.get_record_count(filter_query)
    
    async def get_notes_by_object(self, object_id: str) -> int:
        """Get count of notes for a specific object"""
        filter_query = f"_objectid_value eq '{object_id}'"
        return await self.get_record_count(filter_query)
    
    async def get_notes_created_after(self, date_threshold: str) -> int:
        """Get count of notes created after a specific date"""
        filter_query = f"createdon gt {date_threshold}"
        return await self.get_record_count(filter_query)
    
    async def get_note_summary_stats(self) -> Dict[str, Any]:
        """Get summary statistics for notes"""
        logger.info("Gathering note summary statistics...")
        
        try:
            # Get total count
            total_notes = await self.get_record_count()
            
            # Get counts for recent records (last 30 days)
            recent_threshold = "2024-12-01T00:00:00Z"  # Adjust as needed
            recent_notes = await self.get_notes_created_after(recent_threshold)
            
            # Get counts by entity type (common ones)
            account_notes = await self.get_notes_by_entity_type(1)  # Account
            contact_notes = await self.get_notes_by_entity_type(2)  # Contact
            opportunity_notes = await self.get_notes_by_entity_type(3)  # Opportunity
            
            return {
                'total_notes': total_notes,
                'recent_notes': recent_notes,
                'account_notes': account_notes,
                'contact_notes': contact_notes,
                'opportunity_notes': opportunity_notes,
                'entity_name': self.get_entity_name(),
                'extraction_timestamp': self.get_current_timestamp()
            }
            
        except Exception as e:
            logger.error(f"Failed to get note summary stats: {str(e)}")
            return {
                'error': str(e),
                'entity_name': self.get_entity_name()
            }
    
    def get_current_timestamp(self) -> str:
        """Get current timestamp in ISO format"""
        from datetime import datetime
        return datetime.utcnow().isoformat() + 'Z'