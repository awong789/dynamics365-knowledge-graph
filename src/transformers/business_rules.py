"""
Business Rules Engine for Transformation Logic

This module implements a flexible business rules engine that applies
business logic and transformations to D365 data during the ETL process.
"""

from typing import Dict, List, Any, Optional, Callable, Union
from dataclasses import dataclass
from datetime import datetime, date
from decimal import Decimal
import re
from loguru import logger


@dataclass
class BusinessRule:
    """A single business rule definition"""
    name: str
    entity_name: str
    rule_type: str  # field_transformation, conditional_logic, computed_field, data_enrichment
    trigger_conditions: Dict[str, Any]
    actions: List[Dict[str, Any]]
    priority: int = 100
    enabled: bool = True
    description: str = ""


@dataclass
class RuleExecutionResult:
    """Result of executing a business rule"""
    rule_name: str
    success: bool
    changes_made: List[str]
    errors: List[str]
    warnings: List[str]


@dataclass
class RuleSetExecutionResult:
    """Result of executing a set of business rules"""
    entity_name: str
    record_id: str
    total_rules_executed: int
    successful_rules: int
    failed_rules: int
    rule_results: List[RuleExecutionResult]
    final_record: Dict[str, Any]


class BusinessRulesEngine:
    """
    Flexible business rules engine for data transformation
    """
    
    def __init__(self, config: Dict[str, Any]):
        """Initialize business rules engine"""
        self.config = config
        self.rules = self._load_business_rules()
        self.rule_functions = self._register_rule_functions()
        logger.info(f"BusinessRulesEngine initialized with {len(self.rules)} rule sets")
    
    def _load_business_rules(self) -> Dict[str, List[BusinessRule]]:
        """Load business rules for all entities"""
        rules_by_entity = {}
        
        # Load rules from configuration or define them programmatically
        for entity_config in self.config['d365']['entities']:
            entity_name = entity_config['name']
            entity_rules = self._create_entity_rules(entity_name)
            rules_by_entity[entity_name] = entity_rules
        
        return rules_by_entity
    
    def _create_entity_rules(self, entity_name: str) -> List[BusinessRule]:
        """Create business rules for a specific entity"""
        rules = []
        
        # Common rules for all entities
        rules.extend(self._create_common_rules(entity_name))
        
        # Entity-specific rules
        if entity_name == 'account':
            rules.extend(self._create_account_rules())
        elif entity_name == 'contact':
            rules.extend(self._create_contact_rules())
        elif entity_name == 'lead':
            rules.extend(self._create_lead_rules())
        elif entity_name == 'opportunity':
            rules.extend(self._create_opportunity_rules())
        elif entity_name == 'salesorder':
            rules.extend(self._create_order_rules())
        elif entity_name == 'invoice':
            rules.extend(self._create_invoice_rules())
        elif entity_name in ['email', 'phonecall', 'appointment']:
            rules.extend(self._create_activity_rules(entity_name))
        elif entity_name == 'annotation':
            rules.extend(self._create_note_rules())
        
        # Sort rules by priority
        rules.sort(key=lambda r: r.priority)
        return rules
    
    def _create_common_rules(self, entity_name: str) -> List[BusinessRule]:
        """Create common rules that apply to all entities"""
        return [
            BusinessRule(
                name="set_entity_metadata",
                entity_name=entity_name,
                rule_type="computed_field",
                trigger_conditions={},
                actions=[
                    {"type": "set_field", "field": "entity_category", "function": "determine_entity_category"},
                    {"type": "set_field", "field": "record_type", "function": "determine_record_type"},
                    {"type": "set_field", "field": "extraction_timestamp", "function": "get_current_timestamp"}
                ],
                priority=10,
                description="Set common metadata fields for all entities"
            ),
            BusinessRule(
                name="calculate_data_quality",
                entity_name=entity_name,
                rule_type="computed_field",
                trigger_conditions={},
                actions=[
                    {"type": "set_field", "field": "data_quality_score", "function": "calculate_quality_score"}
                ],
                priority=90,
                description="Calculate data quality score"
            ),
            BusinessRule(
                name="create_display_name",
                entity_name=entity_name,
                rule_type="computed_field",
                trigger_conditions={},
                actions=[
                    {"type": "set_field", "field": "display_name", "function": "generate_display_name"}
                ],
                priority=80,
                description="Generate display name for the entity"
            )
        ]
    
    def _create_account_rules(self) -> List[BusinessRule]:
        """Create account-specific business rules"""
        return [
            BusinessRule(
                name="standardize_account_phone",
                entity_name="account",
                rule_type="field_transformation",
                trigger_conditions={"field_exists": "telephone1"},
                actions=[
                    {"type": "transform_field", "field": "telephone1", "function": "format_phone_number"},
                    {"type": "set_field", "field": "primary_phone", "source": "telephone1"}
                ],
                priority=30,
                description="Standardize account phone number format"
            ),
            BusinessRule(
                name="create_location_summary",
                entity_name="account",
                rule_type="computed_field",
                trigger_conditions={},
                actions=[
                    {"type": "set_field", "field": "location_summary", "function": "build_location_summary"}
                ],
                priority=50,
                description="Create location summary from address fields"
            ),
            BusinessRule(
                name="validate_account_email",
                entity_name="account",
                rule_type="field_transformation",
                trigger_conditions={"field_exists": "emailaddress1"},
                actions=[
                    {"type": "transform_field", "field": "emailaddress1", "function": "validate_and_format_email"}
                ],
                priority=40,
                description="Validate and format account email address"
            )
        ]
    
    def _create_contact_rules(self) -> List[BusinessRule]:
        """Create contact-specific business rules"""
        return [
            BusinessRule(
                name="derive_name_components",
                entity_name="contact",
                rule_type="computed_field",
                trigger_conditions={"field_exists": "fullname"},
                actions=[
                    {"type": "set_field", "field": "first_name_derived", "function": "extract_first_name"},
                    {"type": "set_field", "field": "last_name_derived", "function": "extract_last_name"}
                ],
                priority=20,
                description="Derive first and last names from full name"
            ),
            BusinessRule(
                name="check_parent_account",
                entity_name="contact",
                rule_type="conditional_logic",
                trigger_conditions={},
                actions=[
                    {"type": "set_field", "field": "has_parent_account", "function": "check_parent_account_exists"}
                ],
                priority=60,
                description="Check if contact has a parent account"
            ),
            BusinessRule(
                name="standardize_contact_phone",
                entity_name="contact",
                rule_type="field_transformation",
                trigger_conditions={"field_exists": "telephone1"},
                actions=[
                    {"type": "transform_field", "field": "telephone1", "function": "format_phone_number"}
                ],
                priority=30,
                description="Standardize contact phone number"
            )
        ]
    
    def _create_lead_rules(self) -> List[BusinessRule]:
        """Create lead-specific business rules"""
        return [
            BusinessRule(
                name="map_lead_quality",
                entity_name="lead",
                rule_type="field_transformation",
                trigger_conditions={"field_exists": "leadqualitycode"},
                actions=[
                    {"type": "set_field", "field": "lead_quality_text", "function": "map_lead_quality_code"}
                ],
                priority=40,
                description="Map lead quality code to text"
            ),
            BusinessRule(
                name="map_lead_status",
                entity_name="lead",
                rule_type="field_transformation",
                trigger_conditions={"field_exists": "leadstatus"},
                actions=[
                    {"type": "set_field", "field": "lead_status_text", "function": "map_lead_status_code"}
                ],
                priority=40,
                description="Map lead status code to text"
            ),
            BusinessRule(
                name="determine_business_type",
                entity_name="lead",
                rule_type="computed_field",
                trigger_conditions={},
                actions=[
                    {"type": "set_field", "field": "business_type", "function": "determine_business_type"}
                ],
                priority=50,
                description="Determine business type from company name"
            )
        ]
    
    def _create_opportunity_rules(self) -> List[BusinessRule]:
        """Create opportunity-specific business rules"""
        return [
            BusinessRule(
                name="format_financial_values",
                entity_name="opportunity",
                rule_type="field_transformation",
                trigger_conditions={"field_exists": "estimatedvalue"},
                actions=[
                    {"type": "set_field", "field": "estimated_value_formatted", "function": "format_currency"},
                    {"type": "set_field", "field": "deal_size_category", "function": "categorize_deal_size"}
                ],
                priority=40,
                description="Format estimated value and categorize deal size"
            ),
            BusinessRule(
                name="categorize_probability",
                entity_name="opportunity",
                rule_type="computed_field",
                trigger_conditions={"field_exists": "probability"},
                actions=[
                    {"type": "set_field", "field": "probability_formatted", "function": "format_probability"},
                    {"type": "set_field", "field": "probability_category", "function": "categorize_probability"}
                ],
                priority=40,
                description="Format and categorize opportunity probability"
            ),
            BusinessRule(
                name="map_opportunity_state",
                entity_name="opportunity",
                rule_type="field_transformation",
                trigger_conditions={"field_exists": "statecode"},
                actions=[
                    {"type": "set_field", "field": "state_text", "function": "map_opportunity_state_code"},
                    {"type": "set_field", "field": "status_text", "function": "map_opportunity_status_code"}
                ],
                priority=30,
                description="Map opportunity state and status codes"
            )
        ]
    
    def _create_order_rules(self) -> List[BusinessRule]:
        """Create sales order specific business rules"""
        return [
            BusinessRule(
                name="format_order_amount",
                entity_name="salesorder",
                rule_type="field_transformation",
                trigger_conditions={"field_exists": "totalamount"},
                actions=[
                    {"type": "set_field", "field": "total_amount_formatted", "function": "format_currency"},
                    {"type": "set_field", "field": "order_size_category", "function": "categorize_order_size"}
                ],
                priority=40,
                description="Format total amount and categorize order size"
            ),
            BusinessRule(
                name="map_order_state",
                entity_name="salesorder",
                rule_type="field_transformation",
                trigger_conditions={"field_exists": "statecode"},
                actions=[
                    {"type": "set_field", "field": "state_text", "function": "map_order_state_code"}
                ],
                priority=30,
                description="Map order state code to text"
            )
        ]
    
    def _create_invoice_rules(self) -> List[BusinessRule]:
        """Create invoice-specific business rules"""
        return [
            BusinessRule(
                name="format_invoice_amount",
                entity_name="invoice",
                rule_type="field_transformation",
                trigger_conditions={"field_exists": "totalamount"},
                actions=[
                    {"type": "set_field", "field": "total_amount_formatted", "function": "format_currency"},
                    {"type": "set_field", "field": "invoice_size_category", "function": "categorize_invoice_size"}
                ],
                priority=40,
                description="Format total amount and categorize invoice size"
            ),
            BusinessRule(
                name="check_delivery_status",
                entity_name="invoice",
                rule_type="conditional_logic",
                trigger_conditions={},
                actions=[
                    {"type": "set_field", "field": "is_delivered", "function": "check_delivery_status"}
                ],
                priority=50,
                description="Check if invoice has been delivered"
            )
        ]
    
    def _create_activity_rules(self, entity_name: str) -> List[BusinessRule]:
        """Create activity-specific business rules"""
        return [
            BusinessRule(
                name="set_activity_type",
                entity_name=entity_name,
                rule_type="computed_field",
                trigger_conditions={},
                actions=[
                    {"type": "set_field", "field": "activity_type", "function": "determine_activity_type"}
                ],
                priority=20,
                description="Set activity type based on entity"
            ),
            BusinessRule(
                name="check_regarding_relationship",
                entity_name=entity_name,
                rule_type="conditional_logic",
                trigger_conditions={},
                actions=[
                    {"type": "set_field", "field": "has_regarding", "function": "check_regarding_exists"}
                ],
                priority=60,
                description="Check if activity has regarding relationship"
            )
        ]
    
    def _create_note_rules(self) -> List[BusinessRule]:
        """Create note/annotation specific business rules"""
        return [
            BusinessRule(
                name="analyze_note_content",
                entity_name="annotation",
                rule_type="computed_field",
                trigger_conditions={"field_exists": "notetext"},
                actions=[
                    {"type": "set_field", "field": "note_length", "function": "calculate_note_length"},
                    {"type": "set_field", "field": "note_size_category", "function": "categorize_note_size"},
                    {"type": "set_field", "field": "approximate_word_count", "function": "count_words"}
                ],
                priority=40,
                description="Analyze note content and metadata"
            ),
            BusinessRule(
                name="check_parent_object",
                entity_name="annotation",
                rule_type="conditional_logic",
                trigger_conditions={},
                actions=[
                    {"type": "set_field", "field": "has_parent_object", "function": "check_parent_object_exists"},
                    {"type": "set_field", "field": "parent_entity_type", "function": "determine_parent_entity_type"}
                ],
                priority=50,
                description="Check parent object relationship"
            )
        ]
    
    def _register_rule_functions(self) -> Dict[str, Callable]:
        """Register all available rule functions"""
        return {
            # Common functions
            "determine_entity_category": self._determine_entity_category,
            "determine_record_type": self._determine_record_type,
            "get_current_timestamp": self._get_current_timestamp,
            "calculate_quality_score": self._calculate_quality_score,
            "generate_display_name": self._generate_display_name,
            
            # Field transformation functions
            "format_phone_number": self._format_phone_number,
            "validate_and_format_email": self._validate_and_format_email,
            "format_currency": self._format_currency,
            "format_probability": self._format_probability,
            
            # Name parsing functions
            "extract_first_name": self._extract_first_name,
            "extract_last_name": self._extract_last_name,
            
            # Business logic functions
            "build_location_summary": self._build_location_summary,
            "check_parent_account_exists": self._check_parent_account_exists,
            "categorize_deal_size": self._categorize_deal_size,
            "categorize_probability": self._categorize_probability,
            "categorize_order_size": self._categorize_order_size,
            "categorize_invoice_size": self._categorize_invoice_size,
            "categorize_note_size": self._categorize_note_size,
            
            # Mapping functions
            "map_lead_quality_code": self._map_lead_quality_code,
            "map_lead_status_code": self._map_lead_status_code,
            "map_opportunity_state_code": self._map_opportunity_state_code,
            "map_opportunity_status_code": self._map_opportunity_status_code,
            "map_order_state_code": self._map_order_state_code,
            
            # Analysis functions
            "determine_business_type": self._determine_business_type,
            "determine_activity_type": self._determine_activity_type,
            "calculate_note_length": self._calculate_note_length,
            "count_words": self._count_words,
            
            # Relationship checking functions
            "check_regarding_exists": self._check_regarding_exists,
            "check_delivery_status": self._check_delivery_status,
            "check_parent_object_exists": self._check_parent_object_exists,
            "determine_parent_entity_type": self._determine_parent_entity_type
        }
    
    def execute_rules_for_record(
        self, 
        entity_name: str, 
        record: Dict[str, Any]
    ) -> RuleSetExecutionResult:
        """Execute all applicable business rules for a single record"""
        
        if entity_name not in self.rules:
            logger.warning(f"No business rules found for entity: {entity_name}")
            return RuleSetExecutionResult(
                entity_name=entity_name,
                record_id=str(record.get('id', 'unknown')),
                total_rules_executed=0,
                successful_rules=0,
                failed_rules=0,
                rule_results=[],
                final_record=record.copy()
            )
        
        rules = self.rules[entity_name]
        rule_results = []
        working_record = record.copy()
        successful_rules = 0
        failed_rules = 0
        
        for rule in rules:
            if not rule.enabled:
                continue
                
            if self._check_trigger_conditions(rule, working_record):
                result = self._execute_single_rule(rule, working_record)
                rule_results.append(result)
                
                if result.success:
                    successful_rules += 1
                else:
                    failed_rules += 1
        
        primary_key = self._get_primary_key_for_entity(entity_name)
        record_id = str(working_record.get(primary_key, 'unknown'))
        
        return RuleSetExecutionResult(
            entity_name=entity_name,
            record_id=record_id,
            total_rules_executed=len(rule_results),
            successful_rules=successful_rules,
            failed_rules=failed_rules,
            rule_results=rule_results,
            final_record=working_record
        )
    
    def _check_trigger_conditions(self, rule: BusinessRule, record: Dict[str, Any]) -> bool:
        """Check if rule trigger conditions are met"""
        if not rule.trigger_conditions:
            return True  # No conditions means always trigger
        
        for condition_type, condition_value in rule.trigger_conditions.items():
            if condition_type == "field_exists":
                if condition_value not in record or record[condition_value] is None:
                    return False
            elif condition_type == "field_equals":
                field_name, expected_value = condition_value
                if record.get(field_name) != expected_value:
                    return False
            elif condition_type == "field_not_empty":
                if not record.get(condition_value) or str(record.get(condition_value)).strip() == "":
                    return False
        
        return True
    
    def _execute_single_rule(self, rule: BusinessRule, record: Dict[str, Any]) -> RuleExecutionResult:
        """Execute a single business rule"""
        changes_made = []
        errors = []
        warnings = []
        
        try:
            for action in rule.actions:
                action_type = action["type"]
                
                if action_type == "set_field":
                    self._execute_set_field_action(action, record, changes_made)
                elif action_type == "transform_field":
                    self._execute_transform_field_action(action, record, changes_made)
                elif action_type == "conditional_set":
                    self._execute_conditional_set_action(action, record, changes_made)
                else:
                    warnings.append(f"Unknown action type: {action_type}")
            
            return RuleExecutionResult(
                rule_name=rule.name,
                success=True,
                changes_made=changes_made,
                errors=errors,
                warnings=warnings
            )
            
        except Exception as e:
            errors.append(f"Rule execution failed: {str(e)}")
            return RuleExecutionResult(
                rule_name=rule.name,
                success=False,
                changes_made=changes_made,
                errors=errors,
                warnings=warnings
            )
    
    def _execute_set_field_action(
        self, 
        action: Dict[str, Any], 
        record: Dict[str, Any], 
        changes_made: List[str]
    ):
        """Execute a set_field action"""
        field = action["field"]
        
        if "function" in action:
            function_name = action["function"]
            if function_name in self.rule_functions:
                new_value = self.rule_functions[function_name](record)
                record[field] = new_value
                changes_made.append(f"Set {field} = {new_value} (via {function_name})")
        elif "source" in action:
            source_field = action["source"]
            if source_field in record:
                record[field] = record[source_field]
                changes_made.append(f"Copied {source_field} to {field}")
        elif "value" in action:
            record[field] = action["value"]
            changes_made.append(f"Set {field} = {action['value']}")
    
    def _execute_transform_field_action(
        self, 
        action: Dict[str, Any], 
        record: Dict[str, Any], 
        changes_made: List[str]
    ):
        """Execute a transform_field action"""
        field = action["field"]
        function_name = action["function"]
        
        if function_name in self.rule_functions and field in record:
            original_value = record[field]
            transformed_value = self.rule_functions[function_name](original_value)
            record[field] = transformed_value
            changes_made.append(f"Transformed {field}: {original_value} -> {transformed_value}")
    
    def _execute_conditional_set_action(
        self, 
        action: Dict[str, Any], 
        record: Dict[str, Any], 
        changes_made: List[str]
    ):
        """Execute a conditional_set action"""
        condition = action["condition"]
        field = action["field"]
        
        if self._evaluate_condition(condition, record):
            if "value" in action:
                record[field] = action["value"]
                changes_made.append(f"Conditionally set {field} = {action['value']}")
            elif "function" in action:
                function_name = action["function"]
                if function_name in self.rule_functions:
                    new_value = self.rule_functions[function_name](record)
                    record[field] = new_value
                    changes_made.append(f"Conditionally set {field} = {new_value}")
    
    def _evaluate_condition(self, condition: Dict[str, Any], record: Dict[str, Any]) -> bool:
        """Evaluate a condition against a record"""
        condition_type = condition.get("type")
        
        if condition_type == "field_exists":
            return condition["field"] in record and record[condition["field"]] is not None
        elif condition_type == "field_equals":
            return record.get(condition["field"]) == condition["value"]
        elif condition_type == "field_greater_than":
            try:
                return float(record.get(condition["field"], 0)) > condition["value"]
            except (ValueError, TypeError):
                return False
        
        return False
    
    # Rule function implementations
    def _determine_entity_category(self, record: Dict[str, Any]) -> str:
        """Determine entity category based on entity type"""
        entity_categories = {
            'account': 'Customer',
            'contact': 'Customer',
            'lead': 'Marketing',
            'opportunity': 'Sales',
            'salesorder': 'Sales',
            'invoice': 'Sales',
            'email': 'Communication',
            'phonecall': 'Communication',
            'appointment': 'Communication',
            'annotation': 'Content'
        }
        
        # Try to determine from record type or default logic
        record_type = record.get('record_type', '').lower()
        return entity_categories.get(record_type, 'General')
    
    def _determine_record_type(self, record: Dict[str, Any]) -> str:
        """Determine record type from entity structure"""
        # This would be set by the calling context
        return record.get('entity_type', 'Unknown')
    
    def _get_current_timestamp(self, record: Dict[str, Any]) -> str:
        """Get current timestamp"""
        return datetime.utcnow().isoformat() + 'Z'
    
    def _calculate_quality_score(self, record: Dict[str, Any]) -> float:
        """Calculate a basic data quality score"""
        # This is a simplified implementation
        total_fields = len(record)
        populated_fields = sum(1 for v in record.values() if v is not None and str(v).strip() != "")
        
        if total_fields == 0:
            return 0.0
        
        return (populated_fields / total_fields) * 100.0
    
    def _generate_display_name(self, record: Dict[str, Any]) -> str:
        """Generate a display name for the record"""
        # Try different naming strategies based on available fields
        if 'name' in record and record['name']:
            return str(record['name'])
        elif 'fullname' in record and record['fullname']:
            return str(record['fullname'])
        elif 'subject' in record and record['subject']:
            return str(record['subject'])
        else:
            # Generate from ID or entity type
            entity_type = record.get('entity_type', 'Record')
            record_id = record.get('id', 'Unknown')
            return f"{entity_type} {record_id}"
    
    def _format_phone_number(self, phone: Any) -> Optional[str]:
        """Format phone number to standard format"""
        if not phone:
            return None
        
        phone_str = str(phone).strip()
        digits = re.sub(r'\D', '', phone_str)
        
        if len(digits) == 10:
            return f"({digits[:3]}) {digits[3:6]}-{digits[6:]}"
        elif len(digits) == 11 and digits[0] == '1':
            return f"+1 ({digits[1:4]}) {digits[4:7]}-{digits[7:]}"
        else:
            return phone_str
    
    def _validate_and_format_email(self, email: Any) -> Optional[str]:
        """Validate and format email address"""
        if not email:
            return None
        
        email_str = str(email).strip().lower()
        email_pattern = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
        
        if re.match(email_pattern, email_str):
            return email_str
        return None
    
    def _format_currency(self, amount: Any) -> str:
        """Format currency amount"""
        if amount is None:
            return "N/A"
        
        try:
            amount_float = float(amount)
            return f"${amount_float:,.2f}"
        except (ValueError, TypeError):
            return "N/A"
    
    def _format_probability(self, probability: Any) -> str:
        """Format probability as percentage"""
        if probability is None:
            return "N/A"
        
        try:
            prob_float = float(probability)
            return f"{prob_float:.1f}%"
        except (ValueError, TypeError):
            return "N/A"
    
    def _extract_first_name(self, record: Dict[str, Any]) -> Optional[str]:
        """Extract first name from full name"""
        full_name = record.get('fullname', '')
        if not full_name:
            return None
        
        parts = str(full_name).strip().split()
        return parts[0] if parts else None
    
    def _extract_last_name(self, record: Dict[str, Any]) -> Optional[str]:
        """Extract last name from full name"""
        full_name = record.get('fullname', '')
        if not full_name:
            return None
        
        parts = str(full_name).strip().split()
        return parts[-1] if len(parts) > 1 else None
    
    def _build_location_summary(self, record: Dict[str, Any]) -> str:
        """Build location summary from address fields"""
        city = record.get('address1_city', '')
        country = record.get('address1_country', '')
        
        parts = [part for part in [city, country] if part and str(part).strip()]
        return ', '.join(parts) if parts else 'Unknown Location'
    
    def _check_parent_account_exists(self, record: Dict[str, Any]) -> bool:
        """Check if contact has parent account"""
        return bool(record.get('_parentcustomerid_value'))
    
    def _categorize_deal_size(self, record: Dict[str, Any]) -> str:
        """Categorize opportunity deal size"""
        estimated_value = record.get('estimatedvalue')
        if not estimated_value:
            return 'Unknown'
        
        try:
            amount = float(estimated_value)
            if amount >= 100000:
                return 'Large'
            elif amount >= 25000:
                return 'Medium'
            elif amount >= 5000:
                return 'Small'
            else:
                return 'Micro'
        except (ValueError, TypeError):
            return 'Unknown'
    
    def _categorize_probability(self, record: Dict[str, Any]) -> str:
        """Categorize opportunity probability"""
        probability = record.get('probability')
        if probability is None:
            return 'Unknown'
        
        try:
            prob = float(probability)
            if prob >= 75:
                return 'High'
            elif prob >= 50:
                return 'Medium'
            elif prob >= 25:
                return 'Low'
            else:
                return 'Very Low'
        except (ValueError, TypeError):
            return 'Unknown'
    
    def _categorize_order_size(self, record: Dict[str, Any]) -> str:
        """Categorize order size"""
        total_amount = record.get('totalamount')
        if not total_amount:
            return 'Unknown'
        
        try:
            amount = float(total_amount)
            if amount >= 50000:
                return 'Large'
            elif amount >= 10000:
                return 'Medium'
            elif amount >= 1000:
                return 'Small'
            else:
                return 'Micro'
        except (ValueError, TypeError):
            return 'Unknown'
    
    def _categorize_invoice_size(self, record: Dict[str, Any]) -> str:
        """Categorize invoice size"""
        return self._categorize_order_size(record)  # Same logic as order size
    
    def _categorize_note_size(self, record: Dict[str, Any]) -> str:
        """Categorize note size based on length"""
        note_length = record.get('note_length', 0)
        
        try:
            length = int(note_length)
            if length >= 1000:
                return 'Long'
            elif length >= 250:
                return 'Medium'
            elif length >= 50:
                return 'Short'
            else:
                return 'Very Short'
        except (ValueError, TypeError):
            return 'Unknown'
    
    def _map_lead_quality_code(self, code: Any) -> str:
        """Map lead quality code to text"""
        quality_mapping = {
            1: 'Hot',
            2: 'Warm',
            3: 'Cold'
        }
        
        try:
            return quality_mapping.get(int(code), 'Unknown')
        except (ValueError, TypeError):
            return 'Unknown'
    
    def _map_lead_status_code(self, code: Any) -> str:
        """Map lead status code to text"""
        status_mapping = {
            1: 'New',
            2: 'Contacted',
            3: 'Qualified',
            4: 'Lost',
            5: 'Cannot Contact',
            6: 'No Longer Interested',
            7: 'Canceled'
        }
        
        try:
            return status_mapping.get(int(code), 'Unknown')
        except (ValueError, TypeError):
            return 'Unknown'
    
    def _map_opportunity_state_code(self, record: Dict[str, Any]) -> str:
        """Map opportunity state code to text"""
        state_code = record.get('statecode')
        state_mapping = {
            0: 'Open',
            1: 'Won',
            2: 'Lost'
        }
        
        try:
            return state_mapping.get(int(state_code), 'Unknown')
        except (ValueError, TypeError):
            return 'Unknown'
    
    def _map_opportunity_status_code(self, record: Dict[str, Any]) -> str:
        """Map opportunity status code to text"""
        status_code = record.get('statuscode')
        # This is a simplified mapping - in practice, you'd have more detailed mappings
        status_mapping = {
            1: 'In Progress',
            2: 'On Hold',
            3: 'Won',
            4: 'Canceled',
            5: 'Out-Sold'
        }
        
        try:
            return status_mapping.get(int(status_code), 'Unknown')
        except (ValueError, TypeError):
            return 'Unknown'
    
    def _map_order_state_code(self, record: Dict[str, Any]) -> str:
        """Map order state code to text"""
        state_code = record.get('statecode')
        state_mapping = {
            0: 'Active',
            1: 'Submitted',
            2: 'Canceled',
            3: 'Fulfilled',
            4: 'Invoiced'
        }
        
        try:
            return state_mapping.get(int(state_code), 'Unknown')
        except (ValueError, TypeError):
            return 'Unknown'
    
    def _determine_business_type(self, record: Dict[str, Any]) -> str:
        """Determine business type from company name"""
        company_name = record.get('companyname', '').lower()
        
        if any(term in company_name for term in ['llc', 'inc', 'corp', 'ltd']):
            return 'Corporation'
        elif any(term in company_name for term in ['consulting', 'services']):
            return 'Services'
        elif any(term in company_name for term in ['tech', 'software', 'digital']):
            return 'Technology'
        else:
            return 'Other'
    
    def _determine_activity_type(self, record: Dict[str, Any]) -> str:
        """Determine activity type from entity"""
        entity_type = record.get('entity_type', '').lower()
        activity_types = {
            'email': 'Email Communication',
            'phonecall': 'Phone Communication',
            'appointment': 'Meeting'
        }
        return activity_types.get(entity_type, 'Activity')
    
    def _calculate_note_length(self, record: Dict[str, Any]) -> int:
        """Calculate note text length"""
        note_text = record.get('notetext', '')
        return len(str(note_text)) if note_text else 0
    
    def _count_words(self, record: Dict[str, Any]) -> int:
        """Count words in note text"""
        note_text = record.get('notetext', '')
        if not note_text:
            return 0
        
        words = str(note_text).split()
        return len(words)
    
    def _check_regarding_exists(self, record: Dict[str, Any]) -> bool:
        """Check if activity has regarding relationship"""
        return bool(record.get('regardingobjectid'))
    
    def _check_delivery_status(self, record: Dict[str, Any]) -> bool:
        """Check if invoice has been delivered"""
        return bool(record.get('datedelivered'))
    
    def _check_parent_object_exists(self, record: Dict[str, Any]) -> bool:
        """Check if note has parent object"""
        return bool(record.get('objectid'))
    
    def _determine_parent_entity_type(self, record: Dict[str, Any]) -> str:
        """Determine parent entity type from object type code"""
        type_code = record.get('objecttypecode')
        if not type_code:
            return 'Unknown'
        
        type_mapping = {
            1: 'Account',
            2: 'Contact',
            3: 'Opportunity',
            4: 'Lead',
            1088: 'Order',
            1090: 'Invoice'
        }
        
        try:
            return type_mapping.get(int(type_code), 'Unknown')
        except (ValueError, TypeError):
            return 'Unknown'
    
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