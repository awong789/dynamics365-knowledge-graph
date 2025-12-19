"""
Data Validation for Transformation Pipeline

This module provides comprehensive data validation for the D365 to Neo4j
transformation pipeline, including field validation, referential integrity,
and data quality checks.
"""

from typing import Dict, List, Any, Optional, Set, Union
from dataclasses import dataclass
from datetime import datetime
import re
from decimal import Decimal
from loguru import logger

from .field_mapper import FieldMapping, EntityFieldMapping
from .relationship_builder import RelationshipRecord


@dataclass
class ValidationRule:
    """A single validation rule"""
    name: str
    field: str
    rule_type: str  # required, format, range, custom
    parameters: Dict[str, Any]
    severity: str = 'error'  # error, warning, info
    message_template: str = ""


@dataclass
class ValidationResult:
    """Result of a validation check"""
    is_valid: bool
    field: str
    rule_name: str
    severity: str
    message: str
    actual_value: Any = None
    expected_value: Any = None


@dataclass
class EntityValidationResult:
    """Validation result for an entire entity record"""
    entity_name: str
    record_id: str
    is_valid: bool
    results: List[ValidationResult]
    data_quality_score: float


@dataclass
class DataQualityMetrics:
    """Data quality metrics for a dataset"""
    total_records: int
    valid_records: int
    invalid_records: int
    completeness_score: float
    accuracy_score: float
    consistency_score: float
    overall_quality_score: float
    validation_results: List[EntityValidationResult]


class DataValidator:
    """
    Comprehensive data validator for the transformation pipeline
    """
    
    def __init__(self, config: Dict[str, Any], field_mapper=None):
        """Initialize data validator"""
        self.config = config
        self.field_mapper = field_mapper
        self.data_quality_config = config.get('data_quality', {})
        self.validation_rules = self._build_validation_rules()
        logger.info("DataValidator initialized")
    
    def _build_validation_rules(self) -> Dict[str, List[ValidationRule]]:
        """Build validation rules for each entity"""
        rules = {}
        
        # Get data quality configuration
        quality_config = self.data_quality_config.get('validation', {})
        
        for entity_config in self.config['d365']['entities']:
            entity_name = entity_config['name']
            entity_rules = []
            
            # Required field validation
            if quality_config.get('check_required_fields', True):
                entity_rules.extend(self._build_required_field_rules(entity_config))
            
            # Email format validation
            if quality_config.get('validate_email_format', True):
                entity_rules.extend(self._build_email_validation_rules(entity_config))
            
            # Phone format validation
            if quality_config.get('validate_phone_format', True):
                entity_rules.extend(self._build_phone_validation_rules(entity_config))
            
            # Custom entity-specific rules
            entity_rules.extend(self._build_entity_specific_rules(entity_name))
            
            rules[entity_name] = entity_rules
        
        return rules
    
    def _build_required_field_rules(self, entity_config: Dict[str, Any]) -> List[ValidationRule]:
        """Build required field validation rules"""
        rules = []
        entity_name = entity_config['name']
        primary_key = entity_config['primary_key']
        
        # Primary key is always required
        rules.append(ValidationRule(
            name=f"required_{primary_key}",
            field=primary_key,
            rule_type="required",
            parameters={},
            severity="error",
            message_template=f"Primary key {primary_key} is required"
        ))
        
        # Entity-specific required fields
        required_fields_by_entity = {
            'account': ['name'],
            'contact': ['fullname'],
            'lead': ['fullname'],
            'opportunity': ['name'],
            'salesorder': ['name'],
            'invoice': ['name'],
            'email': ['subject'],
            'phonecall': ['subject'],
            'appointment': ['subject'],
            'annotation': ['notetext']
        }
        
        required_fields = required_fields_by_entity.get(entity_name, [])
        for field in required_fields:
            if field in entity_config.get('select_fields', []):
                rules.append(ValidationRule(
                    name=f"required_{field}",
                    field=field,
                    rule_type="required",
                    parameters={},
                    severity="error",
                    message_template=f"Required field {field} cannot be empty"
                ))
        
        return rules
    
    def _build_email_validation_rules(self, entity_config: Dict[str, Any]) -> List[ValidationRule]:
        """Build email format validation rules"""
        rules = []
        
        # Find email fields
        email_fields = [field for field in entity_config.get('select_fields', []) 
                       if 'email' in field.lower()]
        
        for email_field in email_fields:
            rules.append(ValidationRule(
                name=f"email_format_{email_field}",
                field=email_field,
                rule_type="format",
                parameters={
                    "regex": r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
                },
                severity="warning",
                message_template=f"Invalid email format in {email_field}"
            ))
        
        return rules
    
    def _build_phone_validation_rules(self, entity_config: Dict[str, Any]) -> List[ValidationRule]:
        """Build phone format validation rules"""
        rules = []
        
        # Find phone fields
        phone_fields = [field for field in entity_config.get('select_fields', [])
                       if any(phone_term in field.lower() for phone_term in ['telephone', 'phone', 'fax'])]
        
        for phone_field in phone_fields:
            rules.append(ValidationRule(
                name=f"phone_format_{phone_field}",
                field=phone_field,
                rule_type="format",
                parameters={
                    "regex": r'^[\+]?[1-9]?[\d\s\-\(\)]{7,15}$'
                },
                severity="warning",
                message_template=f"Invalid phone format in {phone_field}"
            ))
        
        return rules
    
    def _build_entity_specific_rules(self, entity_name: str) -> List[ValidationRule]:
        """Build entity-specific validation rules"""
        rules = []
        
        if entity_name == 'account':
            # Account-specific rules
            rules.extend([
                ValidationRule(
                    name="account_name_length",
                    field="name",
                    rule_type="range",
                    parameters={"min_length": 1, "max_length": 160},
                    severity="warning",
                    message_template="Account name should be between 1 and 160 characters"
                )
            ])
        
        elif entity_name == 'contact':
            # Contact-specific rules
            rules.extend([
                ValidationRule(
                    name="contact_fullname_length",
                    field="fullname",
                    rule_type="range",
                    parameters={"min_length": 1, "max_length": 160},
                    severity="warning",
                    message_template="Contact fullname should be between 1 and 160 characters"
                ),
                ValidationRule(
                    name="contact_parent_account",
                    field="_parentcustomerid_value",
                    rule_type="custom",
                    parameters={"function": "validate_parent_account"},
                    severity="info",
                    message_template="Contact should have a parent account"
                )
            ])
        
        elif entity_name == 'opportunity':
            # Opportunity-specific rules
            rules.extend([
                ValidationRule(
                    name="opportunity_estimated_value",
                    field="estimatedvalue",
                    rule_type="range",
                    parameters={"min_value": 0, "max_value": 10000000},
                    severity="warning",
                    message_template="Opportunity estimated value should be reasonable"
                ),
                ValidationRule(
                    name="opportunity_probability",
                    field="probability",
                    rule_type="range",
                    parameters={"min_value": 0, "max_value": 100},
                    severity="error",
                    message_template="Opportunity probability must be between 0 and 100"
                )
            ])
        
        elif entity_name in ['salesorder', 'invoice']:
            # Financial entity rules
            rules.extend([
                ValidationRule(
                    name=f"{entity_name}_total_amount",
                    field="totalamount",
                    rule_type="range",
                    parameters={"min_value": 0},
                    severity="error",
                    message_template=f"{entity_name.title()} total amount cannot be negative"
                )
            ])
        
        return rules
    
    def validate_entity_record(
        self, 
        entity_name: str, 
        record: Dict[str, Any]
    ) -> EntityValidationResult:
        """Validate a single entity record"""
        
        if entity_name not in self.validation_rules:
            logger.warning(f"No validation rules found for entity: {entity_name}")
            return EntityValidationResult(
                entity_name=entity_name,
                record_id=str(record.get('id', 'unknown')),
                is_valid=True,
                results=[],
                data_quality_score=100.0
            )
        
        results = []
        rules = self.validation_rules[entity_name]
        
        for rule in rules:
            validation_result = self._validate_field(record, rule)
            if validation_result:
                results.append(validation_result)
        
        # Calculate overall validity and quality score
        error_count = sum(1 for r in results if r.severity == 'error')
        is_valid = error_count == 0
        
        quality_score = self._calculate_record_quality_score(record, results, entity_name)
        
        primary_key = self._get_primary_key_for_entity(entity_name)
        record_id = str(record.get(primary_key, 'unknown'))
        
        return EntityValidationResult(
            entity_name=entity_name,
            record_id=record_id,
            is_valid=is_valid,
            results=results,
            data_quality_score=quality_score
        )
    
    def _validate_field(self, record: Dict[str, Any], rule: ValidationRule) -> Optional[ValidationResult]:
        """Validate a single field against a rule"""
        field_value = record.get(rule.field)
        
        if rule.rule_type == "required":
            return self._validate_required(field_value, rule)
        elif rule.rule_type == "format":
            return self._validate_format(field_value, rule)
        elif rule.rule_type == "range":
            return self._validate_range(field_value, rule)
        elif rule.rule_type == "custom":
            return self._validate_custom(record, rule)
        
        return None
    
    def _validate_required(self, value: Any, rule: ValidationRule) -> Optional[ValidationResult]:
        """Validate required field"""
        is_valid = value is not None and str(value).strip() != ""
        
        if not is_valid:
            return ValidationResult(
                is_valid=False,
                field=rule.field,
                rule_name=rule.name,
                severity=rule.severity,
                message=rule.message_template,
                actual_value=value
            )
        
        return None
    
    def _validate_format(self, value: Any, rule: ValidationRule) -> Optional[ValidationResult]:
        """Validate field format using regex"""
        if value is None or str(value).strip() == "":
            return None  # Skip format validation for empty values
        
        regex_pattern = rule.parameters.get("regex", "")
        if not regex_pattern:
            return None
        
        is_valid = bool(re.match(regex_pattern, str(value)))
        
        if not is_valid:
            return ValidationResult(
                is_valid=False,
                field=rule.field,
                rule_name=rule.name,
                severity=rule.severity,
                message=rule.message_template,
                actual_value=value
            )
        
        return None
    
    def _validate_range(self, value: Any, rule: ValidationRule) -> Optional[ValidationResult]:
        """Validate field range/length"""
        if value is None:
            return None
        
        parameters = rule.parameters
        
        # String length validation
        if "min_length" in parameters or "max_length" in parameters:
            str_value = str(value)
            length = len(str_value)
            
            min_length = parameters.get("min_length", 0)
            max_length = parameters.get("max_length", float('inf'))
            
            if not (min_length <= length <= max_length):
                return ValidationResult(
                    is_valid=False,
                    field=rule.field,
                    rule_name=rule.name,
                    severity=rule.severity,
                    message=rule.message_template,
                    actual_value=length,
                    expected_value=f"{min_length}-{max_length}"
                )
        
        # Numeric value validation
        if "min_value" in parameters or "max_value" in parameters:
            try:
                numeric_value = float(value)
                min_value = parameters.get("min_value", float('-inf'))
                max_value = parameters.get("max_value", float('inf'))
                
                if not (min_value <= numeric_value <= max_value):
                    return ValidationResult(
                        is_valid=False,
                        field=rule.field,
                        rule_name=rule.name,
                        severity=rule.severity,
                        message=rule.message_template,
                        actual_value=numeric_value,
                        expected_value=f"{min_value}-{max_value}"
                    )
            except (ValueError, TypeError):
                return ValidationResult(
                    is_valid=False,
                    field=rule.field,
                    rule_name=rule.name,
                    severity=rule.severity,
                    message=f"Invalid numeric value in {rule.field}",
                    actual_value=value
                )
        
        return None
    
    def _validate_custom(self, record: Dict[str, Any], rule: ValidationRule) -> Optional[ValidationResult]:
        """Validate using custom function"""
        function_name = rule.parameters.get("function")
        
        if function_name == "validate_parent_account":
            return self._validate_parent_account(record, rule)
        
        # Add more custom validation functions as needed
        return None
    
    def _validate_parent_account(self, record: Dict[str, Any], rule: ValidationRule) -> Optional[ValidationResult]:
        """Custom validation for parent account relationship"""
        parent_id = record.get("_parentcustomerid_value")
        
        if not parent_id:
            return ValidationResult(
                is_valid=False,
                field=rule.field,
                rule_name=rule.name,
                severity=rule.severity,
                message=rule.message_template,
                actual_value=parent_id
            )
        
        return None
    
    def _calculate_record_quality_score(
        self, 
        record: Dict[str, Any], 
        validation_results: List[ValidationResult],
        entity_name: str
    ) -> float:
        """Calculate data quality score for a record"""
        
        # Start with base score
        score = 100.0
        
        # Deduct points for validation failures
        for result in validation_results:
            if result.severity == 'error':
                score -= 20.0
            elif result.severity == 'warning':
                score -= 10.0
            elif result.severity == 'info':
                score -= 2.0
        
        # Calculate completeness score
        completeness_score = self._calculate_completeness_score(record, entity_name)
        
        # Combine scores (weighted average)
        final_score = (score * 0.7) + (completeness_score * 0.3)
        
        return max(0.0, min(100.0, final_score))
    
    def _calculate_completeness_score(self, record: Dict[str, Any], entity_name: str) -> float:
        """Calculate completeness score based on populated fields"""
        if entity_name not in self.config['d365']['entities']:
            return 100.0
        
        entity_config = next(e for e in self.config['d365']['entities'] if e['name'] == entity_name)
        select_fields = entity_config.get('select_fields', [])
        
        if not select_fields:
            return 100.0
        
        populated_fields = sum(1 for field in select_fields 
                             if record.get(field) is not None and str(record.get(field)).strip() != "")
        
        return (populated_fields / len(select_fields)) * 100.0
    
    def validate_dataset(
        self, 
        entity_name: str, 
        records: List[Dict[str, Any]]
    ) -> DataQualityMetrics:
        """Validate an entire dataset"""
        
        logger.info(f"Validating dataset for {entity_name} ({len(records)} records)")
        
        validation_results = []
        valid_count = 0
        total_quality_score = 0.0
        
        for record in records:
            result = self.validate_entity_record(entity_name, record)
            validation_results.append(result)
            
            if result.is_valid:
                valid_count += 1
            
            total_quality_score += result.data_quality_score
        
        # Calculate overall metrics
        total_records = len(records)
        invalid_records = total_records - valid_count
        
        completeness_score = self._calculate_dataset_completeness(records, entity_name)
        accuracy_score = (valid_count / total_records * 100) if total_records > 0 else 0
        consistency_score = self._calculate_consistency_score(records)
        overall_quality_score = total_quality_score / total_records if total_records > 0 else 0
        
        metrics = DataQualityMetrics(
            total_records=total_records,
            valid_records=valid_count,
            invalid_records=invalid_records,
            completeness_score=completeness_score,
            accuracy_score=accuracy_score,
            consistency_score=consistency_score,
            overall_quality_score=overall_quality_score,
            validation_results=validation_results
        )
        
        logger.info(f"Dataset validation complete. Quality score: {overall_quality_score:.1f}%")
        return metrics
    
    def _calculate_dataset_completeness(self, records: List[Dict[str, Any]], entity_name: str) -> float:
        """Calculate overall completeness score for dataset"""
        if not records:
            return 0.0
        
        completeness_scores = [self._calculate_completeness_score(record, entity_name) for record in records]
        return sum(completeness_scores) / len(completeness_scores)
    
    def _calculate_consistency_score(self, records: List[Dict[str, Any]]) -> float:
        """Calculate consistency score (simplified implementation)"""
        if not records:
            return 100.0
        
        # This is a simplified consistency check
        # In practice, you might check for consistent data formats, 
        # value distributions, etc.
        
        # Check for consistent data types in key fields
        consistency_issues = 0
        total_checks = 0
        
        # Sample some key fields to check
        key_fields = ['name', 'fullname', 'subject', 'emailaddress1', 'telephone1']
        
        for field in key_fields:
            field_values = [record.get(field) for record in records if record.get(field) is not None]
            
            if field_values:
                # Check type consistency
                first_type = type(field_values[0])
                inconsistent_types = sum(1 for v in field_values if type(v) != first_type)
                consistency_issues += inconsistent_types
                total_checks += len(field_values)
        
        if total_checks == 0:
            return 100.0
        
        consistency_score = ((total_checks - consistency_issues) / total_checks) * 100
        return max(0.0, consistency_score)
    
    def _get_primary_key_for_entity(self, entity_name: str) -> str:
        """Get primary key field name for an entity"""
        primary_keys = {
            'account': 'accountid',
            'contact': 'contactid', 
            'lead': 'leadid',
            'opportunity': 'opportunityid',
            'salesorder': 'salesorderid',
            'invoice': 'invoiceid',
            'email': 'activityid',
            'phonecall': 'activityid',
            'appointment': 'activityid',
            'annotation': 'annotationid'
        }
        return primary_keys.get(entity_name, f"{entity_name}id")
    
    def validate_relationships(self, relationships: List[RelationshipRecord]) -> List[ValidationResult]:
        """Validate relationship records"""
        results = []
        
        for relationship in relationships:
            # Check for required relationship fields
            if not relationship.from_node_id:
                results.append(ValidationResult(
                    is_valid=False,
                    field="from_node_id",
                    rule_name="relationship_from_id_required",
                    severity="error",
                    message="Relationship from_node_id is required"
                ))
            
            if not relationship.to_node_id:
                results.append(ValidationResult(
                    is_valid=False,
                    field="to_node_id",
                    rule_name="relationship_to_id_required",
                    severity="error",
                    message="Relationship to_node_id is required"
                ))
            
            # Check for self-references (might be valid in some cases)
            if (relationship.from_node_id == relationship.to_node_id and 
                relationship.from_node_label == relationship.to_node_label):
                results.append(ValidationResult(
                    is_valid=True,
                    field="self_reference",
                    rule_name="relationship_self_reference",
                    severity="info",
                    message="Self-referencing relationship detected"
                ))
        
        return results