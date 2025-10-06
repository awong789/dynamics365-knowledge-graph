"""
Field Mapper for D365 Entity Transformations

This module handles mapping and transformation of individual fields
from D365 entities to Neo4j node properties.
"""

from typing import Dict, List, Any, Optional, Union, Callable
from dataclasses import dataclass
from datetime import datetime, date
from decimal import Decimal
import re
from loguru import logger


@dataclass
class FieldMapping:
    """Configuration for a single field mapping"""
    source_field: str
    target_property: str
    data_type: str
    transformer: Optional[str] = None
    default_value: Any = None
    required: bool = False
    validation_regex: Optional[str] = None
    description: Optional[str] = None


@dataclass
class EntityFieldMapping:
    """Field mappings for a complete entity"""
    entity_name: str
    node_label: str
    primary_key_mapping: FieldMapping
    field_mappings: List[FieldMapping]
    computed_mappings: List[FieldMapping]


class FieldTransformer:
    """Collection of field transformation functions"""
    
    @staticmethod
    def to_string(value: Any) -> Optional[str]:
        """Convert value to string"""
        if value is None:
            return None
        return str(value).strip() if str(value).strip() else None
    
    @staticmethod
    def to_integer(value: Any) -> Optional[int]:
        """Convert value to integer"""
        if value is None:
            return None
        try:
            return int(float(value))
        except (ValueError, TypeError):
            return None
    
    @staticmethod
    def to_float(value: Any) -> Optional[float]:
        """Convert value to float"""
        if value is None:
            return None
        try:
            return float(value)
        except (ValueError, TypeError):
            return None
    
    @staticmethod
    def to_boolean(value: Any) -> Optional[bool]:
        """Convert value to boolean"""
        if value is None:
            return None
        if isinstance(value, bool):
            return value
        if isinstance(value, (int, float)):
            return value != 0
        if isinstance(value, str):
            return value.lower() in ('true', '1', 'yes', 'on', 'enabled')
        return bool(value)
    
    @staticmethod
    def to_datetime(value: Any) -> Optional[str]:
        """Convert value to ISO datetime string"""
        if value is None:
            return None
        
        try:
            if isinstance(value, str):
                # Handle various datetime formats from D365
                if 'T' in value:
                    dt = datetime.fromisoformat(value.replace('Z', '+00:00'))
                else:
                    dt = datetime.fromisoformat(value)
                return dt.isoformat()
            elif isinstance(value, datetime):
                return value.isoformat()
            elif isinstance(value, date):
                return datetime.combine(value, datetime.min.time()).isoformat()
            else:
                return None
        except (ValueError, TypeError):
            return None
    
    @staticmethod
    def format_phone(value: Any) -> Optional[str]:
        """Format phone number to standard format"""
        if not value:
            return None
        
        phone = str(value).strip()
        # Remove all non-digits
        digits = re.sub(r'\D', '', phone)
        
        if len(digits) == 10:
            return f"({digits[:3]}) {digits[3:6]}-{digits[6:]}"
        elif len(digits) == 11 and digits[0] == '1':
            return f"+1 ({digits[1:4]}) {digits[4:7]}-{digits[7:]}"
        else:
            return phone  # Return original if can't format
    
    @staticmethod
    def format_email(value: Any) -> Optional[str]:
        """Format and validate email address"""
        if not value:
            return None
        
        email = str(value).strip().lower()
        # Basic email validation
        email_pattern = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
        if re.match(email_pattern, email):
            return email
        return None
    
    @staticmethod
    def format_currency(value: Any) -> Optional[str]:
        """Format currency amount"""
        if value is None:
            return None
        
        try:
            amount = float(value)
            return f"${amount:,.2f}"
        except (ValueError, TypeError):
            return None
    
    @staticmethod
    def extract_first_name(full_name: str) -> Optional[str]:
        """Extract first name from full name"""
        if not full_name:
            return None
        
        parts = full_name.strip().split()
        return parts[0] if parts else None
    
    @staticmethod
    def extract_last_name(full_name: str) -> Optional[str]:
        """Extract last name from full name"""
        if not full_name:
            return None
        
        parts = full_name.strip().split()
        return parts[-1] if len(parts) > 1 else None
    
    @staticmethod
    def generate_display_name(record: Dict[str, Any], template: str) -> str:
        """Generate display name using template"""
        try:
            return template.format(**record)
        except (KeyError, ValueError):
            return f"Unknown {record.get('entity_type', 'Entity')}"


class FieldMapper:
    """
    Maps D365 entity fields to Neo4j node properties
    """
    
    def __init__(self, config: Dict[str, Any]):
        """Initialize field mapper with configuration"""
        self.config = config
        self.transformers = self._build_transformers()
        self.entity_mappings = self._build_entity_mappings()
        logger.info("FieldMapper initialized")
    
    def _build_transformers(self) -> Dict[str, Callable]:
        """Build dictionary of available transformers"""
        return {
            'string': FieldTransformer.to_string,
            'integer': FieldTransformer.to_integer,
            'float': FieldTransformer.to_float,
            'boolean': FieldTransformer.to_boolean,
            'datetime': FieldTransformer.to_datetime,
            'phone': FieldTransformer.format_phone,
            'email': FieldTransformer.format_email,
            'currency': FieldTransformer.format_currency,
            'first_name': FieldTransformer.extract_first_name,
            'last_name': FieldTransformer.extract_last_name
        }
    
    def _build_entity_mappings(self) -> Dict[str, EntityFieldMapping]:
        """Build entity field mappings from configuration"""
        mappings = {}
        
        for entity_config in self.config['d365']['entities']:
            entity_name = entity_config['name']
            node_label = entity_config['node_label']
            primary_key = entity_config['primary_key']
            select_fields = entity_config['select_fields']
            
            # Primary key mapping
            primary_key_mapping = FieldMapping(
                source_field=primary_key,
                target_property=primary_key,
                data_type='STRING',
                required=True,
                description=f"Primary key for {entity_name}"
            )
            
            # Field mappings
            field_mappings = []
            for field in select_fields:
                if field != primary_key:  # Primary key handled separately
                    field_mapping = self._create_field_mapping(field, entity_name)
                    field_mappings.append(field_mapping)
            
            # Computed mappings
            computed_mappings = self._create_computed_mappings(entity_name)
            
            mappings[entity_name] = EntityFieldMapping(
                entity_name=entity_name,
                node_label=node_label,
                primary_key_mapping=primary_key_mapping,
                field_mappings=field_mappings,
                computed_mappings=computed_mappings
            )
        
        return mappings
    
    def _create_field_mapping(self, field_name: str, entity_name: str) -> FieldMapping:
        """Create field mapping for a specific field"""
        
        # Determine data type and transformer
        data_type, transformer = self._infer_field_type_and_transformer(field_name, entity_name)
        
        # Determine if field is required
        required = self._is_field_required(field_name, entity_name)
        
        # Create validation regex if needed
        validation_regex = self._get_validation_regex(field_name)
        
        return FieldMapping(
            source_field=field_name,
            target_property=field_name,
            data_type=data_type,
            transformer=transformer,
            required=required,
            validation_regex=validation_regex,
            description=f"Mapped from D365 {entity_name}.{field_name}"
        )
    
    def _infer_field_type_and_transformer(self, field_name: str, entity_name: str) -> tuple[str, Optional[str]]:
        """Infer data type and transformer for a field"""
        
        # ID fields
        if field_name.endswith('id') or field_name.endswith('_value'):
            return 'STRING', 'string'
        
        # Date/time fields
        if any(date_suffix in field_name.lower() for date_suffix in ['createdon', 'modifiedon', 'date', 'time', 'start', 'end']):
            return 'DATETIME', 'datetime'
        
        # Email fields
        if 'email' in field_name.lower():
            return 'STRING', 'email'
        
        # Phone fields
        if any(phone_field in field_name.lower() for phone_field in ['telephone', 'phone', 'fax']):
            return 'STRING', 'phone'
        
        # Numeric fields
        if any(num_field in field_name.lower() for num_field in ['amount', 'value', 'number', 'count', 'duration', 'probability']):
            if 'amount' in field_name.lower() or 'value' in field_name.lower():
                return 'FLOAT', 'float'
            return 'FLOAT', 'float'
        
        # Boolean fields  
        if any(bool_field in field_name.lower() for bool_field in ['is', 'has', 'can']):
            return 'BOOLEAN', 'boolean'
        
        # Status/code fields (usually integers)
        if field_name.endswith('code') or field_name.endswith('state'):
            return 'INTEGER', 'integer'
        
        # Default to string
        return 'STRING', 'string'
    
    def _is_field_required(self, field_name: str, entity_name: str) -> bool:
        """Determine if a field is required"""
        # Primary keys are always required (handled separately)
        # Name/title fields are usually required
        if field_name in ['name', 'fullname', 'subject', 'firstname', 'lastname']:
            return True
        
        # Email fields for contacts/leads often required
        if entity_name in ['contact', 'lead'] and 'email' in field_name.lower():
            return True
        
        return False
    
    def _get_validation_regex(self, field_name: str) -> Optional[str]:
        """Get validation regex for field if applicable"""
        if 'email' in field_name.lower():
            return r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
        
        if any(phone_field in field_name.lower() for phone_field in ['telephone', 'phone']):
            return r'^[\+]?[1-9]?[\d\s\-\(\)]{7,15}$'
        
        return None
    
    def _create_computed_mappings(self, entity_name: str) -> List[FieldMapping]:
        """Create computed field mappings for an entity"""
        computed_mappings = []
        
        # Base computed properties for all entities
        base_computed = [
            FieldMapping('entity_category', 'entity_category', 'STRING', 'string', description="Entity category"),
            FieldMapping('record_type', 'record_type', 'STRING', 'string', description="Record type"),
            FieldMapping('data_quality_score', 'data_quality_score', 'FLOAT', 'float', description="Data quality score"),
            FieldMapping('display_name', 'display_name', 'STRING', 'string', required=True, description="Display name"),
            FieldMapping('extraction_timestamp', 'extraction_timestamp', 'DATETIME', 'datetime', description="Extraction timestamp")
        ]
        computed_mappings.extend(base_computed)
        
        # Entity-specific computed properties
        entity_specific = self._get_entity_specific_computed_mappings(entity_name)
        computed_mappings.extend(entity_specific)
        
        return computed_mappings
    
    def _get_entity_specific_computed_mappings(self, entity_name: str) -> List[FieldMapping]:
        """Get entity-specific computed field mappings"""
        mappings = []
        
        if entity_name == 'account':
            mappings.extend([
                FieldMapping('location_summary', 'location_summary', 'STRING', 'string', description="Location summary"),
                FieldMapping('primary_phone', 'primary_phone', 'STRING', 'phone', description="Primary phone number")
            ])
        
        elif entity_name == 'contact':
            mappings.extend([
                FieldMapping('has_parent_account', 'has_parent_account', 'BOOLEAN', 'boolean', description="Has parent account"),
                FieldMapping('first_name_derived', 'first_name_derived', 'STRING', 'first_name', description="Derived first name"),
                FieldMapping('last_name_derived', 'last_name_derived', 'STRING', 'last_name', description="Derived last name")
            ])
        
        elif entity_name == 'lead':
            mappings.extend([
                FieldMapping('lead_quality_text', 'lead_quality_text', 'STRING', 'string', description="Lead quality text"),
                FieldMapping('lead_status_text', 'lead_status_text', 'STRING', 'string', description="Lead status text"),
                FieldMapping('business_type', 'business_type', 'STRING', 'string', description="Business type")
            ])
        
        elif entity_name == 'opportunity':
            mappings.extend([
                FieldMapping('estimated_value_formatted', 'estimated_value_formatted', 'STRING', 'currency', description="Formatted estimated value"),
                FieldMapping('probability_formatted', 'probability_formatted', 'STRING', 'string', description="Formatted probability"),
                FieldMapping('deal_size_category', 'deal_size_category', 'STRING', 'string', description="Deal size category"),
                FieldMapping('probability_category', 'probability_category', 'STRING', 'string', description="Probability category"),
                FieldMapping('state_text', 'state_text', 'STRING', 'string', description="State text"),
                FieldMapping('status_text', 'status_text', 'STRING', 'string', description="Status text")
            ])
        
        # Add more entity-specific mappings as needed
        
        return mappings
    
    def map_entity_fields(self, entity_name: str, record: Dict[str, Any]) -> Dict[str, Any]:
        """Map all fields for an entity record"""
        if entity_name not in self.entity_mappings:
            raise ValueError(f"No field mappings found for entity: {entity_name}")
        
        mapping = self.entity_mappings[entity_name]
        result = {}
        
        # Map primary key
        primary_value = self._transform_field_value(
            record.get(mapping.primary_key_mapping.source_field),
            mapping.primary_key_mapping
        )
        result[mapping.primary_key_mapping.target_property] = primary_value
        
        # Map regular fields
        for field_mapping in mapping.field_mappings:
            source_value = record.get(field_mapping.source_field)
            transformed_value = self._transform_field_value(source_value, field_mapping)
            
            # Only include non-null values unless field is required
            if transformed_value is not None or field_mapping.required:
                result[field_mapping.target_property] = transformed_value
        
        # Map computed fields (these will be calculated later by the extractor)
        for computed_mapping in mapping.computed_mappings:
            # Set placeholder for computed fields - they will be populated by business logic
            if computed_mapping.default_value is not None:
                result[computed_mapping.target_property] = computed_mapping.default_value
        
        return result
    
    def _transform_field_value(self, value: Any, field_mapping: FieldMapping) -> Any:
        """Transform a field value using the specified transformer"""
        if value is None:
            return field_mapping.default_value
        
        # Apply transformer if specified
        if field_mapping.transformer and field_mapping.transformer in self.transformers:
            transformer = self.transformers[field_mapping.transformer]
            transformed_value = transformer(value)
        else:
            transformed_value = value
        
        # Validate if regex is specified
        if (field_mapping.validation_regex and 
            transformed_value is not None and 
            isinstance(transformed_value, str)):
            if not re.match(field_mapping.validation_regex, transformed_value):
                logger.warning(f"Field {field_mapping.source_field} failed validation: {transformed_value}")
                return None
        
        return transformed_value
    
    def get_entity_mapping(self, entity_name: str) -> Optional[EntityFieldMapping]:
        """Get field mapping for a specific entity"""
        return self.entity_mappings.get(entity_name)
    
    def validate_mapping(self, entity_name: str, record: Dict[str, Any]) -> List[str]:
        """Validate a record against its field mappings"""
        errors = []
        
        if entity_name not in self.entity_mappings:
            errors.append(f"No field mappings found for entity: {entity_name}")
            return errors
        
        mapping = self.entity_mappings[entity_name]
        
        # Validate primary key
        primary_value = record.get(mapping.primary_key_mapping.target_property)
        if not primary_value:
            errors.append(f"Missing required primary key: {mapping.primary_key_mapping.target_property}")
        
        # Validate required fields
        for field_mapping in mapping.field_mappings:
            if field_mapping.required:
                field_value = record.get(field_mapping.target_property)
                if field_value is None:
                    errors.append(f"Missing required field: {field_mapping.target_property}")
        
        return errors