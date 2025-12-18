"""
Base Entity Extractor

This module provides the base class for all D365 entity extractors,
containing common extraction patterns and functionality.
"""

import asyncio
from abc import ABC, abstractmethod
from typing import Dict, Any, List, Optional, AsyncGenerator, Set
from datetime import datetime, timedelta
from dataclasses import dataclass
from pathlib import Path
import json

from loguru import logger

from .client import D365Client, RequestResult
from ..utils.connectivity import load_config
from ..utils.file_manager import FileManager, EntityBatch


@dataclass
class ExtractionResult:
    """Result of an entity extraction operation"""
    entity_name: str
    total_records: int
    success_count: int
    error_count: int
    start_time: datetime
    end_time: datetime
    errors: List[str]
    output_directory: Optional[str] = None
    batches_created: List[EntityBatch] = None
    
    def __post_init__(self):
        if self.batches_created is None:
            self.batches_created = []
    
    @property
    def duration(self) -> timedelta:
        return self.end_time - self.start_time
    
    @property
    def success_rate(self) -> float:
        if self.total_records == 0:
            return 0.0
        return self.success_count / self.total_records
    
    @property
    def total_batches(self) -> int:
        return len(self.batches_created)


@dataclass
class EntityConfig:
    """Configuration for an entity extraction"""
    name: str
    node_label: str
    primary_key: str
    select_fields: List[str]
    expand_fields: List[str] = None
    track_changes: bool = True
    filter_query: Optional[str] = None
    order_by: Optional[str] = None

    def __post_init__(self):
        if self.expand_fields is None:
            self.expand_fields = []


class BaseExtractor(ABC):
    """Base class for all D365 entity extractors"""
    
    def __init__(self, client: Optional[D365Client] = None, config: Optional[Dict[str, Any]] = None, 
                 file_manager: Optional[FileManager] = None):
        """Initialize base extractor"""
        self.config = config or load_config()
        self.d365_config = self.config['d365']
        self.etl_config = self.config.get('etl', {})
        
        # Client can be injected or created
        self.client = client
        self._client_owned = client is None
        
        # File manager for output storage
        self.file_manager = file_manager or FileManager()
        
        # Entity configuration
        self.entity_configs = self._load_entity_configs()
        
        # Extraction settings
        self.batch_size = self.d365_config.get('batch_size', 1000)
        self.track_changes = True
        
        logger.info(f"Initialized {self.__class__.__name__}")
    
    def _load_entity_configs(self) -> Dict[str, EntityConfig]:
        """Load entity configurations from config.yaml"""
        configs = {}
        
        entities = self.d365_config.get('entities', [])
        for entity_data in entities:
            config = EntityConfig(
                name=entity_data['name'],
                node_label=entity_data['node_label'],
                primary_key=entity_data['primary_key'],
                select_fields=entity_data['select_fields'],
                expand_fields=entity_data.get('expand_fields', []),
                track_changes=entity_data.get('track_changes', True),
                filter_query=entity_data.get('filter_query'),
                order_by=entity_data.get('order_by')
            )
            configs[config.name] = config
        
        logger.info(f"Loaded configuration for {len(configs)} entities")
        return configs
    
    async def __aenter__(self):
        """Async context manager entry"""
        if not self.client:
            self.client = D365Client(self.config)
        
        await self.client.__aenter__()
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Async context manager exit"""
        if self.client and self._client_owned:
            await self.client.__aexit__(exc_type, exc_val, exc_tb)
    
    @abstractmethod
    def get_entity_name(self) -> str:
        """Return the D365 entity name this extractor handles"""
        pass
    
    def get_entity_config(self) -> EntityConfig:
        """Get configuration for this extractor's entity"""
        entity_name = self.get_entity_name()
        if entity_name not in self.entity_configs:
            raise ValueError(f"No configuration found for entity: {entity_name}")
        return self.entity_configs[entity_name]
    
    def validate_record(self, record: Dict[str, Any]) -> bool:
        """Validate a single record before processing"""
        entity_config = self.get_entity_config()
        
        # Check if primary key exists
        if entity_config.primary_key not in record:
            logger.warning(f"Record missing primary key {entity_config.primary_key}")
            return False
        
        # Check if primary key has value
        primary_key_value = record.get(entity_config.primary_key)
        if not primary_key_value:
            logger.warning(f"Record has empty primary key {entity_config.primary_key}")
            return False
        
        return True
    
    def transform_record(self, record: Dict[str, Any]) -> Dict[str, Any]:
        """Transform a raw D365 record for graph loading"""
        entity_config = self.get_entity_config()

        # Create base transformed record
        transformed = {
            'entity_type': entity_config.node_label,
            'source_system': 'D365',
            'extracted_at': datetime.utcnow().isoformat()
        }

        # Copy configured fields
        for field in entity_config.select_fields:
            if field in record:
                value = record[field]
                # Handle special D365 field types
                transformed[field] = self._transform_field_value(field, value)

                # For lookup fields (_fieldname_value), also capture the entity type from OData annotations
                if field.startswith('_') and field.endswith('_value'):
                    # D365 provides lookup metadata in format: _fieldname_value@Microsoft.Dynamics.CRM.lookuplogicalname
                    lookup_type_key = f"{field}@Microsoft.Dynamics.CRM.lookuplogicalname"
                    if lookup_type_key in record:
                        # Store the target entity type for relationship building
                        transformed[f"{field}@entitytype"] = record[lookup_type_key]
                        logger.debug(f"Captured lookup type for {field}: {record[lookup_type_key]}")

        # Add any custom transformations
        transformed = self.apply_custom_transformations(transformed, record)

        return transformed
    
    def _transform_field_value(self, field_name: str, value: Any) -> Any:
        """Transform individual field values"""
        if value is None:
            return None
        
        # Handle datetime fields
        if isinstance(value, str) and ('createdon' in field_name.lower() or 
                                      'modifiedon' in field_name.lower() or
                                      'date' in field_name.lower()):
            try:
                # D365 returns dates in ISO format, ensure proper parsing
                if 'T' in value and ('Z' in value or '+' in value):
                    return value  # Already in ISO format
                return value
            except:
                return value
        
        # Handle reference fields (lookup fields end with 'id')
        if field_name.endswith('id') and isinstance(value, str):
            # Remove curly braces from GUID fields
            return value.replace('{', '').replace('}', '')
        
        return value
    
    def apply_custom_transformations(
        self,
        transformed_record: Dict[str, Any],
        original_record: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Apply entity-specific transformations (override in subclasses)"""
        return transformed_record
    
    def create_incremental_filter(self, last_modified: Optional[datetime] = None) -> str:
        """Create OData filter for incremental extraction"""
        if not last_modified:
            # Default to last 24 hours if no timestamp provided
            last_modified = datetime.utcnow() - timedelta(hours=24)
        
        # Format for OData (ISO 8601)
        timestamp_str = last_modified.strftime("%Y-%m-%dT%H:%M:%S.%fZ")
        return f"modifiedon gt {timestamp_str}"
    
    async def extract_records(
        self,
        mode: str = 'full',
        last_modified: Optional[datetime] = None,
        custom_filter: Optional[str] = None,
        save_to_files: bool = True
    ) -> AsyncGenerator[List[Dict[str, Any]], None]:
        """Extract records from D365 entity"""
        entity_config = self.get_entity_config()
        entity_name = entity_config.name
        
        logger.info(f"Starting {mode} extraction for {entity_name}")

        # Build filter query - priority: custom_filter > entity_config.filter_query
        filter_query = custom_filter or entity_config.filter_query

        if mode == 'incremental' and entity_config.track_changes:
            incremental_filter = self.create_incremental_filter(last_modified)
            if filter_query:
                filter_query = f"({filter_query}) and ({incremental_filter})"
            else:
                filter_query = incremental_filter
            logger.info(f"Using incremental filter: {incremental_filter}")

        if filter_query:
            logger.info(f"Applying filter: {filter_query}")
        
        # Extract records using pagination
        total_records = 0
        batch_count = 0
        batch_metadata_list = []
        
        async for batch in self.client.get_all_records_paginated(
            entity_name=entity_name,
            select_fields=entity_config.select_fields,
            expand_fields=entity_config.expand_fields,
            filter_query=filter_query,
            order_by=entity_config.order_by,
            batch_size=self.batch_size
        ):
            batch_count += 1
            total_records += len(batch)
            
            logger.info(f"Processing batch {batch_count} with {len(batch)} {entity_name} records")
            
            # Validate and transform records
            processed_batch = []
            for record in batch:
                if self.validate_record(record):
                    try:
                        transformed = self.transform_record(record)
                        processed_batch.append(transformed)
                    except Exception as e:
                        logger.error(f"Failed to transform {entity_name} record: {str(e)}")
                        continue
            
            if processed_batch:
                # Save to files if requested
                if save_to_files:
                    try:
                        # Get output format from config (default to jsonl)
                        output_format = self.etl_config.get('output', {}).get('format', 'jsonl')

                        batch_metadata = self.file_manager.save_batch(
                            entity_name=entity_name,
                            batch_number=batch_count,
                            records=processed_batch,
                            output_format=output_format
                        )
                        if batch_metadata:
                            batch_metadata_list.append(batch_metadata)
                            
                        # Update run progress
                        self.file_manager.update_run_progress(
                            entity_name=entity_name,
                            records_processed=len(processed_batch),
                            batches_processed=1
                        )
                    except Exception as e:
                        logger.error(f"Failed to save batch {batch_count} to file: {str(e)}")
                        # Continue processing even if file save fails
                
                yield processed_batch
        
        logger.info(f"Completed {mode} extraction for {entity_name}: {total_records} records in {batch_count} batches")
        
        # Save entity summary if we saved to files
        if save_to_files and batch_metadata_list:
            try:
                extraction_duration = 0  # Will be calculated by caller
                self.file_manager.save_entity_summary(
                    entity_name=entity_name,
                    batches=batch_metadata_list,
                    extraction_duration=extraction_duration
                )
            except Exception as e:
                logger.error(f"Failed to save entity summary: {str(e)}")
    
    async def extract_to_files(
        self,
        mode: str = 'full',
        last_modified: Optional[datetime] = None,
        custom_filter: Optional[str] = None
    ) -> ExtractionResult:
        """Extract all records for this entity and save to files"""
        entity_name = self.get_entity_name()
        start_time = datetime.now()
        
        logger.info(f"Starting file-based extraction for {entity_name} (mode: {mode})")
        
        try:
            total_records = 0
            total_batches = 0
            errors = []
            batch_metadata_list = []
            
            # Process all batches
            async for batch in self.extract_records(
                mode=mode,
                last_modified=last_modified,
                custom_filter=custom_filter,
                save_to_files=True
            ):
                total_records += len(batch)
                total_batches += 1
            
            end_time = datetime.now()
            duration_seconds = (end_time - start_time).total_seconds()
            
            # Update entity summary with correct duration
            if hasattr(self.file_manager, 'current_run_dir') and self.file_manager.current_run_dir:
                entity_dir = self.file_manager.get_entity_dir(entity_name)
                # Re-save summary with correct duration
                try:
                    # Get batch metadata from the file manager's last operation
                    batches = getattr(self, '_last_batch_metadata', [])
                    if batches:
                        self.file_manager.save_entity_summary(
                            entity_name=entity_name,
                            batches=batches,
                            extraction_duration=duration_seconds
                        )
                except Exception as e:
                    logger.warning(f"Could not update summary with duration: {str(e)}")
            
            result = ExtractionResult(
                entity_name=entity_name,
                total_records=total_records,
                success_count=total_records,
                error_count=0,
                start_time=start_time,
                end_time=end_time,
                errors=errors,
                output_directory=str(self.file_manager.current_run_dir) if self.file_manager.current_run_dir else None
            )
            
            logger.success(
                f"Completed file extraction for {entity_name}: "
                f"{total_records:,} records in {total_batches} batches, "
                f"duration: {duration_seconds:.1f}s"
            )
            
            return result
            
        except Exception as e:
            end_time = datetime.now()
            error_msg = f"Extraction failed: {str(e)}"
            logger.error(error_msg)
            
            return ExtractionResult(
                entity_name=entity_name,
                total_records=0,
                success_count=0,
                error_count=1,
                start_time=start_time,
                end_time=end_time,
                errors=[error_msg],
                output_directory=str(self.file_manager.current_run_dir) if self.file_manager.current_run_dir else None
            )
    
    async def extract_single_record(self, record_id: str) -> Optional[Dict[str, Any]]:
        """Extract a single record by ID"""
        entity_config = self.get_entity_config()
        entity_name = entity_config.name
        
        logger.debug(f"Extracting single {entity_name} record: {record_id}")
        
        result = await self.client.get_entity_record(
            entity_name=entity_name,
            record_id=record_id,
            select_fields=entity_config.select_fields
        )
        
        if not result.success:
            logger.error(f"Failed to extract {entity_name} record {record_id}: {result.error}")
            return None
        
        record = result.data
        if not record:
            logger.warning(f"No data returned for {entity_name} record {record_id}")
            return None
        
        if not self.validate_record(record):
            logger.error(f"Invalid {entity_name} record {record_id}")
            return None
        
        try:
            return self.transform_record(record)
        except Exception as e:
            logger.error(f"Failed to transform {entity_name} record {record_id}: {str(e)}")
            return None
    
    async def get_record_count(
        self,
        filter_query: Optional[str] = None
    ) -> int:
        """Get total count of records for this entity"""
        entity_config = self.get_entity_config()
        entity_name = entity_config.name
        
        # Use $count endpoint for accurate count
        endpoint = f"{entity_name}s/$count"
        params = {}
        
        if filter_query:
            params['$filter'] = filter_query
        
        result = await self.client.get(endpoint, params=params)
        
        if result.success and result.data:
            try:
                # Count endpoint returns plain text number
                return int(result.data.get('raw_response', '0'))
            except (ValueError, TypeError):
                logger.warning(f"Could not parse count response for {entity_name}")
                return 0
        
        logger.warning(f"Failed to get count for {entity_name}: {result.error}")
        return 0
    
    async def test_extraction(self, limit: int = 10) -> ExtractionResult:
        """Test extraction by pulling a small sample of records"""
        entity_name = self.get_entity_name()
        start_time = datetime.utcnow()
        
        logger.info(f"Testing extraction for {entity_name} (limit: {limit})")
        
        try:
            # Get a small sample of records
            entity_config = self.get_entity_config()
            result = await self.client.get_entity_records(
                entity_name=entity_config.name,
                select_fields=entity_config.select_fields,
                top=limit
            )
            
            end_time = datetime.utcnow()
            
            if not result.success:
                return ExtractionResult(
                    entity_name=entity_name,
                    total_records=0,
                    success_count=0,
                    error_count=1,
                    start_time=start_time,
                    end_time=end_time,
                    errors=[f"API request failed: {result.error}"]
                )
            
            records = result.data.get('value', []) if result.data else []
            total_records = len(records)
            success_count = 0
            errors = []
            
            for record in records:
                if self.validate_record(record):
                    try:
                        self.transform_record(record)
                        success_count += 1
                    except Exception as e:
                        errors.append(f"Transform failed: {str(e)}")
                else:
                    errors.append("Record validation failed")
            
            result_obj = ExtractionResult(
                entity_name=entity_name,
                total_records=total_records,
                success_count=success_count,
                error_count=total_records - success_count,
                start_time=start_time,
                end_time=end_time,
                errors=errors
            )
            
            logger.info(f"Test extraction completed: {success_count}/{total_records} successful")
            return result_obj
            
        except Exception as e:
            end_time = datetime.utcnow()
            logger.error(f"Test extraction failed: {str(e)}")
            
            return ExtractionResult(
                entity_name=entity_name,
                total_records=0,
                success_count=0,
                error_count=1,
                start_time=start_time,
                end_time=end_time,
                errors=[str(e)]
            )