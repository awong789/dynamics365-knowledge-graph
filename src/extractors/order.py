"""
Order Entity Extractors

This module handles extraction of Order and Invoice entities from D365 Dataverse.
These represent sales orders and invoices in the CRM system.
"""

from typing import Dict, Any, Optional
from loguru import logger

from .base import BaseExtractor
from .client import D365Client
from ..utils.file_manager import FileManager


class OrderExtractor(BaseExtractor):
    """Extractor for D365 SalesOrder entities"""
    
    def __init__(self, client: Optional[D365Client] = None, config: Optional[Dict[str, Any]] = None, 
                 file_manager: Optional[FileManager] = None):
        """Initialize Order extractor"""
        super().__init__(client, config, file_manager)
        logger.info("OrderExtractor initialized")
    
    def get_entity_name(self) -> str:
        """Return the D365 entity name"""
        return "salesorder"
    
    def apply_custom_transformations(
        self,
        transformed_record: Dict[str, Any],
        original_record: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Apply order-specific transformations"""
        
        transformed_record['entity_category'] = 'Sales'
        transformed_record['record_type'] = 'Order'
        
        # Create display name
        order_name = transformed_record.get('name', '').strip() if transformed_record.get('name') else ''
        order_number = transformed_record.get('ordernumber', '').strip() if transformed_record.get('ordernumber') else ''
        total_amount = transformed_record.get('totalamount')
        
        if order_name and order_number:
            transformed_record['display_name'] = f"{order_name} ({order_number})"
        elif order_number:
            if total_amount:
                try:
                    amount_formatted = f"${float(total_amount):,.2f}"
                    transformed_record['display_name'] = f"Order {order_number} - {amount_formatted}"
                except (ValueError, TypeError):
                    transformed_record['display_name'] = f"Order {order_number}"
            else:
                transformed_record['display_name'] = f"Order {order_number}"
        elif order_name:
            transformed_record['display_name'] = order_name
        else:
            transformed_record['display_name'] = f"Order {transformed_record.get('salesorderid', 'Unknown')}"
        
        # Handle total amount formatting
        if total_amount is not None:
            try:
                amount_float = float(total_amount)
                transformed_record['total_amount_formatted'] = f"${amount_float:,.2f}"
                
                # Categorize by order size
                if amount_float >= 50000:
                    transformed_record['order_size_category'] = 'Large'
                elif amount_float >= 10000:
                    transformed_record['order_size_category'] = 'Medium'
                elif amount_float >= 1000:
                    transformed_record['order_size_category'] = 'Small'
                else:
                    transformed_record['order_size_category'] = 'Micro'
            except (ValueError, TypeError):
                transformed_record['total_amount_formatted'] = 'N/A'
                transformed_record['order_size_category'] = 'Unknown'
        
        # Handle state code
        state_code = transformed_record.get('statecode')
        if state_code is not None:
            state_mapping = {
                0: 'Active',
                1: 'Submitted',
                2: 'Canceled',
                3: 'Fulfilled',
                4: 'Invoiced'
            }
            transformed_record['state_text'] = state_mapping.get(state_code, 'Unknown')
        
        # Handle submit date
        submit_date = transformed_record.get('submitdate')
        if submit_date:
            try:
                from datetime import datetime
                if isinstance(submit_date, str):
                    if 'T' in submit_date:
                        submit_dt = datetime.fromisoformat(submit_date.replace('Z', '+00:00'))
                    else:
                        submit_dt = datetime.fromisoformat(submit_date)
                    
                    transformed_record['submit_month'] = submit_dt.strftime('%Y-%m')
                    transformed_record['submit_quarter'] = f"Q{((submit_dt.month - 1) // 3) + 1} {submit_dt.year}"
            except Exception as e:
                logger.debug(f"Could not parse submit date {submit_date}: {str(e)}")
        
        quality_score = self._calculate_data_quality_score(transformed_record)
        transformed_record['data_quality_score'] = quality_score
        
        return transformed_record
    
    def _calculate_data_quality_score(self, record: Dict[str, Any]) -> float:
        """Calculate data quality score for the order"""
        score = 0.0
        max_score = 100.0
        
        # Required fields scoring
        if record.get('salesorderid'):
            score += 15  # Primary key exists
        
        if record.get('ordernumber'):
            score += 20  # Order number exists
        
        if record.get('customerid'):
            score += 20  # Customer relationship exists
        
        # Financial information scoring
        if record.get('totalamount') is not None:
            score += 25  # Total amount exists
        
        # Order information scoring
        if record.get('name'):
            score += 10  # Name/description exists
        
        if record.get('submitdate'):
            score += 5  # Submit date exists
        
        # Status information scoring
        if record.get('statecode') is not None:
            score += 3  # State is set
        
        # Timestamp scoring
        if record.get('createdon'):
            score += 1
        
        if record.get('modifiedon'):
            score += 1
        
        return min(score, max_score)
    
    def validate_record(self, record: Dict[str, Any]) -> bool:
        """Enhanced validation for Order records"""
        if not super().validate_record(record):
            return False
        
        # Validate total amount if present
        total_amount = record.get('totalamount')
        if total_amount is not None:
            try:
                amount_float = float(total_amount)
                if amount_float < 0:
                    logger.warning(f"Order {record.get('salesorderid')} has negative total amount: {amount_float}")
                    return False
            except (ValueError, TypeError):
                logger.warning(f"Order {record.get('salesorderid')} has invalid total amount: {total_amount}")
                return False
        
        return True


class InvoiceExtractor(BaseExtractor):
    """Extractor for D365 Invoice entities"""
    
    def __init__(self, client: Optional[D365Client] = None, config: Optional[Dict[str, Any]] = None, 
                 file_manager: Optional[FileManager] = None):
        """Initialize Invoice extractor"""
        super().__init__(client, config, file_manager)
        logger.info("InvoiceExtractor initialized")
    
    def get_entity_name(self) -> str:
        """Return the D365 entity name"""
        return "invoice"
    
    def apply_custom_transformations(
        self,
        transformed_record: Dict[str, Any],
        original_record: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Apply invoice-specific transformations"""
        
        transformed_record['entity_category'] = 'Sales'
        transformed_record['record_type'] = 'Invoice'
        
        # Create display name
        invoice_name = transformed_record.get('name', '').strip() if transformed_record.get('name') else ''
        invoice_number = transformed_record.get('invoicenumber', '').strip() if transformed_record.get('invoicenumber') else ''
        total_amount = transformed_record.get('totalamount')
        
        if invoice_name and invoice_number:
            transformed_record['display_name'] = f"{invoice_name} ({invoice_number})"
        elif invoice_number:
            if total_amount:
                try:
                    amount_formatted = f"${float(total_amount):,.2f}"
                    transformed_record['display_name'] = f"Invoice {invoice_number} - {amount_formatted}"
                except (ValueError, TypeError):
                    transformed_record['display_name'] = f"Invoice {invoice_number}"
            else:
                transformed_record['display_name'] = f"Invoice {invoice_number}"
        elif invoice_name:
            transformed_record['display_name'] = invoice_name
        else:
            transformed_record['display_name'] = f"Invoice {transformed_record.get('invoiceid', 'Unknown')}"
        
        # Handle total amount formatting
        if total_amount is not None:
            try:
                amount_float = float(total_amount)
                transformed_record['total_amount_formatted'] = f"${amount_float:,.2f}"
                
                # Categorize by invoice size
                if amount_float >= 50000:
                    transformed_record['invoice_size_category'] = 'Large'
                elif amount_float >= 10000:
                    transformed_record['invoice_size_category'] = 'Medium'
                elif amount_float >= 1000:
                    transformed_record['invoice_size_category'] = 'Small'
                else:
                    transformed_record['invoice_size_category'] = 'Micro'
            except (ValueError, TypeError):
                transformed_record['total_amount_formatted'] = 'N/A'
                transformed_record['invoice_size_category'] = 'Unknown'
        
        # Handle state code
        state_code = transformed_record.get('statecode')
        if state_code is not None:
            state_mapping = {
                0: 'Active',
                1: 'Closed',
                2: 'Paid',
                3: 'Canceled'
            }
            transformed_record['state_text'] = state_mapping.get(state_code, 'Unknown')
        
        # Handle delivery date
        delivery_date = transformed_record.get('datedelivered')
        if delivery_date:
            try:
                from datetime import datetime
                if isinstance(delivery_date, str):
                    if 'T' in delivery_date:
                        delivery_dt = datetime.fromisoformat(delivery_date.replace('Z', '+00:00'))
                    else:
                        delivery_dt = datetime.fromisoformat(delivery_date)
                    
                    transformed_record['delivery_month'] = delivery_dt.strftime('%Y-%m')
                    transformed_record['delivery_quarter'] = f"Q{((delivery_dt.month - 1) // 3) + 1} {delivery_dt.year}"
                    transformed_record['is_delivered'] = True
                else:
                    transformed_record['is_delivered'] = False
            except Exception as e:
                logger.debug(f"Could not parse delivery date {delivery_date}: {str(e)}")
                transformed_record['is_delivered'] = False
        else:
            transformed_record['is_delivered'] = False
        
        quality_score = self._calculate_data_quality_score(transformed_record)
        transformed_record['data_quality_score'] = quality_score
        
        return transformed_record
    
    def _calculate_data_quality_score(self, record: Dict[str, Any]) -> float:
        """Calculate data quality score for the invoice"""
        score = 0.0
        max_score = 100.0
        
        # Required fields scoring
        if record.get('invoiceid'):
            score += 15  # Primary key exists
        
        if record.get('invoicenumber'):
            score += 20  # Invoice number exists
        
        if record.get('customerid'):
            score += 20  # Customer relationship exists
        
        # Financial information scoring
        if record.get('totalamount') is not None:
            score += 25  # Total amount exists
        
        # Invoice information scoring
        if record.get('name'):
            score += 10  # Name/description exists
        
        if record.get('datedelivered'):
            score += 5  # Delivery date exists
        
        # Status information scoring
        if record.get('statecode') is not None:
            score += 3  # State is set
        
        # Timestamp scoring
        if record.get('createdon'):
            score += 1
        
        if record.get('modifiedon'):
            score += 1
        
        return min(score, max_score)
    
    def validate_record(self, record: Dict[str, Any]) -> bool:
        """Enhanced validation for Invoice records"""
        if not super().validate_record(record):
            return False
        
        # Validate total amount if present
        total_amount = record.get('totalamount')
        if total_amount is not None:
            try:
                amount_float = float(total_amount)
                if amount_float < 0:
                    logger.warning(f"Invoice {record.get('invoiceid')} has negative total amount: {amount_float}")
                    return False
            except (ValueError, TypeError):
                logger.warning(f"Invoice {record.get('invoiceid')} has invalid total amount: {total_amount}")
                return False
        
        return True
    
    def get_current_timestamp(self) -> str:
        """Get current timestamp in ISO format"""
        from datetime import datetime
        return datetime.utcnow().isoformat() + 'Z'


# Add the method to OrderExtractor too
OrderExtractor.get_current_timestamp = InvoiceExtractor.get_current_timestamp